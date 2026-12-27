"""Structured LLM calls with per-task settings, one repair attempt and a fallback model."""

import asyncio
import json
import logging
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from typing import Protocol, TypeVar

import httpx
import openai
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, SecretStr, ValidationError

from app.errors import AppError, ProviderQuotaError, ProviderUnavailableError
from app.llm.nvidia import (
    ModelGoneError,
    ProviderFailure,
    RateLimiter,
    RequestRejectedError,
    retry_after_seconds,
    with_retries,
)
from app.llm.prompts import load_prompt
from app.llm.selection import ModelChoice

logger = logging.getLogger(__name__)
S = TypeVar("S", bound=BaseModel)
T = TypeVar("T")
METHODS = ("json_schema", "tool", "json")
DOWN_SECONDS = 60.0
# NVIDIA refuses calls in waves. Most pass within a minute, but some last for half an hour, so a model
# that refuses again at once rests twice as long as before.
REFUSED_SECONDS = 30.0
LONGEST_REST = 480.0
# How long to wait for a model that refuses calls while another model could answer.
SHORT_PATIENCE = 6.0
# The main model writes clearly better Urdu, so for the text itself it is worth a longer wait.
WRITER_PATIENCE = 14.0
WRITING = ("generate", "repair")
QUICK_TIMEOUT = 45.0  # for a task that would reason but may not
# Without reasoning an answer takes seconds, but NVIDIA sometimes never sends it. After this wait the
# same request is sent a second time, and whichever answers first is used.
SECOND_REQUEST_AFTER = 12.0
_THOUGHTS = re.compile(r"<think>.*?</think>", re.DOTALL)


@dataclass(frozen=True)
class Task:
    thinking: bool
    timeout: float
    max_tokens: int
    budget: int = 0


# thinking=True means the task reasons first when LLM_THINKING is on. A task with a budget also
# reasons when it is off, but only for that many tokens: without it the checker overlooks most
# wrong words (eval/checker.md).
TASKS = {
    "contextualize": Task(False, 20, 800),
    "route": Task(False, 20, 1000),
    "general_answer": Task(False, 30, 1500),
    "rewrite_query": Task(False, 20, 800),
    "grade_documents": Task(True, 120, 8000),
    "generate": Task(True, 120, 8000),
    "repair": Task(True, 120, 8000),
    "verify": Task(True, 120, 8000, budget=250),
}


def thinking_options(model: str, enabled: bool, budget: int = 0) -> dict:
    """The switch differs per model family. Only Nemotron can be told how long to reason."""
    if model.startswith("thinkingmachines/"):  # always reasons; "low" is the least it can do
        return {} if enabled and not budget else {"reasoning_effort": "low"}
    if budget and model.startswith("nvidia/nemotron"):
        return {"chat_template_kwargs": {"enable_thinking": True}, "reasoning_budget": budget}
    name = "thinking" if model.startswith("moonshotai/") else "enable_thinking"
    return {"chat_template_kwargs": {name: enabled and not budget}}


class StructuredOutputError(ProviderUnavailableError):
    """The model answered, but not in the required shape, even after one repair."""


class Llm(Protocol):
    async def structured(self, task: str, data: dict, schema: type[S]) -> S: ...


class ChatTransport(Protocol):
    async def complete(
        self, model: str, messages: list[BaseMessage], task: Task, options: dict
    ) -> AIMessage: ...


class NvidiaChat:
    """One attempt through langchain-openai. Retries live in with_retries."""

    def __init__(
        self, base_url: str, api_key: SecretStr, http_client: httpx.AsyncClient | None = None
    ) -> None:
        self._base_url = base_url
        self._api_key = api_key
        self._http_client = http_client
        self._clients: dict[str, ChatOpenAI] = {}

    def _client(self, model: str) -> ChatOpenAI:
        if model not in self._clients:
            self._clients[model] = ChatOpenAI(
                model=model,
                base_url=self._base_url,
                api_key=self._api_key,
                temperature=0,
                max_retries=0,
                http_async_client=self._http_client,
            )
        return self._clients[model]

    async def complete(
        self, model: str, messages: list[BaseMessage], task: Task, options: dict
    ) -> AIMessage:
        try:
            return await self._client(model).ainvoke(
                messages,
                timeout=task.timeout,
                max_tokens=task.max_tokens,
                extra_body=thinking_options(model, task.thinking, task.budget),
                **options,
            )
        except openai.APIStatusError as exc:
            wait = retry_after_seconds(exc.response.headers)
            raise ProviderFailure(exc.status_code, wait) from exc
        except openai.APITimeoutError as exc:
            raise ProviderFailure(None, timed_out=True) from exc
        except (openai.LengthFinishReasonError, openai.ContentFilterFinishReasonError) as exc:
            # The model rambled to the token limit or was cut off. An empty reply is invalid
            # output, so the usual single repair follows.
            logger.warning("%s stopped early: %s", model, type(exc).__name__)
            return AIMessage("")
        except openai.APIError as exc:  # connection errors and unreadable replies
            raise ProviderFailure(None) from exc


@dataclass(frozen=True)
class Completion:
    value: BaseModel
    first_try: bool
    seconds: float  # model time only, without waiting for the rate limiter


class LlmClient:
    def __init__(
        self,
        transport: ChatTransport,
        limiter: RateLimiter,
        choice: ModelChoice,
        thinking: bool = False,
    ) -> None:
        self._thinking = thinking
        self._transport = transport
        self._limiter = limiter
        self.choice = choice
        self.methods = {model: method for model, method in choice.methods.items()}
        self._resting_until: dict[str, float] = {}
        # How often in a row each model has refused. These rest only because they had too many calls.
        self._refused: dict[str, int] = {}
        self.gone: set[str] = set()

    async def structured(self, task: str, data: dict, schema: type[S]) -> S:
        """Ask the model for this task. The next one is asked only when it is down or refuses."""
        wanted = (self.choice.by_task.get(task), self.choice.primary, self.choice.fallback)
        now = time.monotonic()
        known = [m for m in dict.fromkeys(filter(None, wanted)) if m not in self.gone]
        resting = [m for m in known if self._resting_until.get(m, 0) > now]
        # A model that only refused may answer again by the time that the others have failed.
        usable = [m for m in known if m not in resting] + [m for m in resting if m in self._refused]
        failure: AppError = ProviderUnavailableError()
        for model in usable:  # empty while every model is down: fail at once
            patience = WRITER_PATIENCE if task in WRITING else SHORT_PATIENCE
            if model == usable[-1]:
                patience = None
            try:
                done = await self.complete(model, task, data, schema, patience)
                self._refused.pop(model, None)
                return done.value  # type: ignore[return-value]
            except StructuredOutputError as exc:
                failure = exc  # the model is fine otherwise, so it need not rest
            except ModelGoneError as exc:
                self.gone.add(model)
                logger.error("model %s is no longer available; switching", model)
                failure = exc
            except ProviderQuotaError as exc:
                times = self._refused.get(model, 0)
                # Calls that ran at the same time meet the same wave: they count once.
                if self._resting_until.get(model, 0) <= time.monotonic():
                    self._refused[model] = times + 1
                    rest = min(REFUSED_SECONDS * 2**times, LONGEST_REST)
                    self._resting_until[model] = time.monotonic() + rest
                failure = exc
            except ProviderUnavailableError as exc:
                self._refused.pop(model, None)
                self._resting_until[model] = time.monotonic() + DOWN_SECONDS
                failure = exc
        raise failure

    async def complete(
        self, model: str, task: str, data: dict, schema: type[S], patience: float | None = None
    ) -> Completion:
        """Call one model, moving to the next output method only if the API rejects one."""
        known = self.methods.get(model)
        methods = [known] if known else list(METHODS)
        for method in methods:
            try:
                result = await self.complete_with(method, model, task, data, schema, patience)
            except RequestRejectedError:
                if method == methods[-1]:
                    raise
                continue
            self.methods[model] = method
            return result
        raise AssertionError("unreachable")

    async def complete_with(
        self, method: str, model: str, task: str, data: dict, schema: type[S],
        patience: float | None = None,
    ) -> Completion:  # fmt: skip
        system = load_prompt(task)
        if method == "json":
            shape = json.dumps(schema.model_json_schema(), ensure_ascii=False)
            system += f"\n\nReply with one JSON object only, matching this JSON schema:\n{shape}"
        messages: list[BaseMessage] = [
            SystemMessage(system),
            HumanMessage(json.dumps(data, ensure_ascii=False)),
        ]
        raw, seconds = await self._ask(method, model, task, messages, schema, patience)
        try:
            return Completion(schema.model_validate_json(raw), True, seconds)
        except ValidationError as exc:
            problems = "; ".join(f"{e['loc']}: {e['msg']}" for e in exc.errors()[:5])
        logger.warning("%s returned invalid output for %s; repairing once", model, task)
        messages += [
            AIMessage(raw or "(empty)"),
            HumanMessage(f"That was not valid: {problems}. Reply again with valid JSON only."),
        ]
        raw, more = await self._ask(method, model, task, messages, schema, patience)
        try:
            return Completion(schema.model_validate_json(raw), False, seconds + more)
        except ValidationError as exc:
            raise StructuredOutputError from exc

    def _task(self, name: str) -> Task:
        task = TASKS[name]
        if self._thinking:
            return replace(task, budget=0)
        return replace(task, thinking=False, timeout=min(task.timeout, QUICK_TIMEOUT))

    async def _ask(
        self, method: str, model: str, task: str, messages: list[BaseMessage], schema: type[S],
        patience: float | None,
    ) -> tuple[str, float]:  # fmt: skip
        options = _method_options(method, schema)
        settings = self._task(task)
        seconds = 0.0

        async def once() -> AIMessage:
            nonlocal seconds
            started = time.perf_counter()
            answer = await self._transport.complete(model, messages, settings, options)
            seconds = time.perf_counter() - started
            return answer

        async def again() -> AIMessage:
            await self._limiter.acquire(model)
            logger.info("%s %s is slow; asking a second time", model, task)
            return await once()

        async def quick() -> AIMessage:
            wait = min(SECOND_REQUEST_AFTER, settings.timeout / 4)
            return await first_answer(once, again, wait)

        call = once if settings.thinking else quick
        reply = await with_retries(self._limiter, call, model, task, attempts=2, patience=patience)
        usage = reply.usage_metadata or {}
        logger.info(
            "llm model=%s task=%s seconds=%.2f input_tokens=%s output_tokens=%s",
            model, task, seconds,
            usage.get("input_tokens"), usage.get("output_tokens"),
        )
        if reply.tool_calls:
            return json.dumps(reply.tool_calls[0]["args"], ensure_ascii=False), seconds
        return extract_json(reply.text), seconds


async def first_answer(
    call: Callable[[], Awaitable[T]], again: Callable[[], Awaitable[T]], wait: float
) -> T:
    """Start `again` only if `call` is still running after `wait` seconds. The first success wins."""
    tasks = [asyncio.ensure_future(call())]
    try:
        done, _ = await asyncio.wait(tasks, timeout=wait)
        if not done:
            tasks.append(asyncio.ensure_future(again()))
        for finished in asyncio.as_completed(tasks):
            try:
                return await finished
            except ProviderFailure as exc:
                failure = exc
        raise failure
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


def _method_options(method: str, schema: type[BaseModel]) -> dict:
    definition = {"name": schema.__name__, "schema": schema.model_json_schema()}
    if method == "json_schema":
        return {"response_format": {"type": "json_schema", "json_schema": definition}}
    if method == "tool":
        function = {"name": schema.__name__, "parameters": schema.model_json_schema()}
        return {
            "tools": [{"type": "function", "function": function}],
            "tool_choice": {"type": "function", "function": {"name": schema.__name__}},
        }
    return {}


def extract_json(text: str) -> str:
    """Drop leaked reasoning and code fences around one JSON object."""
    text = _THOUGHTS.sub("", text)
    start, end = text.find("{"), text.rfind("}")
    return text[start : end + 1] if start != -1 and end > start else text
