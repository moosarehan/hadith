import asyncio
import json
import time
from types import SimpleNamespace

import httpx
import pytest
from langchain_core.messages import AIMessage
from pydantic import SecretStr

from app.config import Settings
from app.errors import ProviderQuotaError, ProviderUnavailableError
from app.llm import provider
from app.llm.nvidia import ProviderFailure, RateLimiter
from app.llm.provider import (
    LlmClient,
    NvidiaChat,
    StructuredOutputError,
    extract_json,
    first_answer,
    thinking_options,
)
from app.llm.schemas import GeneralAnswer
from app.llm.selection import ModelChoice, ModelScore, NoUsableModelError, load_choice, select_model
from app.language import detect_language
from tests.conftest import FakeClock

GOOD = '{"answer": "hi", "needs_retrieval": false}'
NEMOTRON, KIMI = "nvidia/nemotron", "moonshotai/kimi"


class ScriptedTransport:
    def __init__(self, *steps):
        self.steps = list(steps)
        self.calls = []

    async def complete(self, model, messages, task, options):
        self.calls.append((model, options, len(messages)))
        step = self.steps.pop(0)
        if isinstance(step, Exception):
            raise step
        return AIMessage(step)


def client(*steps, thinking=False):
    async def no_sleep(_):
        return None

    transport = ScriptedTransport(*steps)
    limiter = RateLimiter(1000, sleep=no_sleep)
    return LlmClient(transport, limiter, ModelChoice("main", "backup"), thinking=thinking), transport


async def ask(llm, task="general_answer"):
    return await llm.structured(task, {"message": "x"}, GeneralAnswer)


async def test_one_repair_then_failure():
    llm, transport = client("nonsense", GOOD)
    assert (await ask(llm)).answer == "hi"
    assert transport.calls[1][2] == 4  # the repair request carries the invalid output
    llm, transport = client("nonsense", "still nonsense", GOOD, GOOD)
    assert (await ask(llm)).answer == "hi"  # another model may do better
    await ask(llm)
    assert [call[0] for call in transport.calls] == ["main", "main", "backup", "main"]  # it need not rest
    llm, transport = client(*["nonsense"] * 4)
    with pytest.raises(StructuredOutputError):
        await ask(llm)
    assert len(transport.calls) == 4


async def test_retired_model_switches_permanently():
    llm, transport = client(ProviderFailure(410), GOOD, GOOD)
    await ask(llm)
    await ask(llm)
    assert [call[0] for call in transport.calls] == ["main", "backup", "backup"]
    assert llm.gone == {"main"}


async def test_outage_uses_fallback_and_all_down_raises():
    llm, transport = client(ProviderFailure(None), ProviderFailure(503), GOOD)
    await ask(llm)
    assert [call[0] for call in transport.calls] == ["main", "main", "backup"]
    llm, _ = client(*[ProviderFailure(500)] * 4)
    with pytest.raises(ProviderUnavailableError):
        await ask(llm)


async def test_a_model_that_refuses_gives_way_after_a_few_seconds():
    clock = FakeClock()
    transport = ScriptedTransport(*[ProviderFailure(429)] * 3, GOOD, GOOD)
    llm = LlmClient(transport, RateLimiter(1000, clock, clock.sleep), ModelChoice("main", "backup"))
    await ask(llm)
    await ask(llm)
    assert [call[0] for call in transport.calls] == ["main"] * 3 + ["backup"] * 2  # and rests a while
    assert 0 < sum(clock.slept) <= 6
    transport = ScriptedTransport(*[ProviderFailure(429)] * 12)
    llm = LlmClient(transport, RateLimiter(1000, clock, clock.sleep), ModelChoice("main", "backup"))
    with pytest.raises(ProviderQuotaError):
        await ask(llm)
    # Nobody else is left, so both are asked once more, the first one longest.
    assert [call[0] for call in transport.calls] == ["main"] * 3 + ["backup"] * 4 + ["main"] * 5


async def test_a_model_that_only_refused_is_asked_again_before_giving_up():
    refused, broken = ProviderFailure(429), ProviderFailure(500)
    llm, transport = client(*[refused] * 3, GOOD, *[broken] * 2, GOOD)
    await ask(llm)
    await ask(llm)
    assert [call[0] for call in transport.calls] == ["main"] * 3 + ["backup"] * 3 + ["main"]


async def test_one_refusal_to_choose_does_not_give_the_text_to_a_weaker_model():
    clock = FakeClock()
    transport = ScriptedTransport(*[ProviderFailure(429)] * 3, GOOD, GOOD)
    llm = LlmClient(transport, RateLimiter(1000, clock, clock.sleep), ModelChoice("main", "backup"))
    await ask(llm, "choose_hadiths")
    await ask(llm, "generate")
    assert [call[0] for call in transport.calls] == ["main"] * 3 + ["backup", "main"]


async def test_a_model_that_answers_in_the_end_need_not_rest():
    """Otherwise the next text would go to the backup alone, and that one may refuse for a minute."""
    clock = FakeClock()
    transport = ScriptedTransport(*[ProviderFailure(429)] * 7, GOOD, GOOD)
    llm = LlmClient(transport, RateLimiter(1000, clock, clock.sleep), ModelChoice("main", "backup"))
    await ask(llm)
    await ask(llm)
    assert [call[0] for call in transport.calls] == ["main"] * 3 + ["backup"] * 4 + ["main"] * 2


async def test_a_model_that_refuses_again_rests_longer_each_time(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(provider, "time", SimpleNamespace(monotonic=lambda: now[0], perf_counter=time.perf_counter))
    refusals = [ProviderFailure(429)] * 3
    llm, transport = client(*refusals, GOOD, *refusals, GOOD, GOOD, GOOD, *refusals, GOOD)
    asked = []
    for moment in (1000, 1031, 1080, 1092, 1093):  # rests until 1030, then until 1091; then it answers
        now[0] = moment
        before = len(transport.calls)
        await ask(llm)
        asked.append([call[0] for call in transport.calls[before:]])
    refused = ["main"] * 3 + ["backup"]
    assert asked == [refused, refused, ["backup"], ["main"], refused]
    assert llm._resting_until["main"] == 1093 + provider.REFUSED_SECONDS  # it answered, so the count starts anew


async def test_another_model_may_do_a_task_first():
    llm, transport = client(GOOD, GOOD, ProviderFailure(429), ProviderFailure(429), ProviderFailure(429), GOOD)
    llm.choice = ModelChoice("main", "", by_task={"grade_documents": ("small",)})
    await ask(llm, "grade_documents")
    await ask(llm, "generate")
    await ask(llm, "grade_documents")
    assert [call[0] for call in transport.calls] == ["small", "main", "small", "small", "small", "main"]


async def test_a_check_goes_to_the_next_model_at_the_first_refusal():
    clock = FakeClock()
    transport = ScriptedTransport(ProviderFailure(429), GOOD)
    choice = ModelChoice("main", "backup", by_task={"verify": ("checker", "second")})
    llm = LlmClient(transport, RateLimiter(1000, clock, clock.sleep), choice)
    await ask(llm, "verify")
    assert [call[0] for call in transport.calls] == ["checker", "second"] and sum(clock.slept) == 0


async def test_a_checking_model_helps_with_everything_but_the_text_itself():
    choice = ModelChoice("main", "", by_task={"verify": ("checker",)})
    clock = FakeClock()
    transport = ScriptedTransport(*[ProviderFailure(429)] * 3, GOOD)
    await ask(LlmClient(transport, RateLimiter(1000, clock, clock.sleep), choice), "route")
    assert [call[0] for call in transport.calls] == ["main"] * 3 + ["checker"]
    transport = ScriptedTransport(*[ProviderFailure(429)] * 20)
    with pytest.raises(ProviderQuotaError):
        await ask(LlmClient(transport, RateLimiter(1000, clock, clock.sleep), choice), "explain")
    assert {call[0] for call in transport.calls} == {"main"}


async def test_method_falls_through_and_is_remembered():
    llm, transport = client(ProviderFailure(400), ProviderFailure(422), GOOD, GOOD)
    await ask(llm)
    await ask(llm)
    options = [call[1] for call in transport.calls]
    assert "response_format" in options[0] and "tools" in options[1] and options[2] == options[3] == {}


async def test_a_stalled_call_is_raced_by_a_second_one():
    stopped = []

    async def hangs():
        try:
            await asyncio.sleep(60)
        except asyncio.CancelledError:
            stopped.append(1)
            raise

    async def answers():
        return "second"

    async def fails():
        raise ProviderFailure(500)

    async def slow():
        await asyncio.sleep(0.05)
        return "first"

    assert await first_answer(hangs, answers, 0.01) == "second"
    assert stopped == [1]  # the loser does not keep running
    assert await first_answer(answers, fails, 1) == "second"  # a quick answer needs no second call
    assert await first_answer(slow, fails, 0.01) == "first"  # a failed second call is no harm
    with pytest.raises(ProviderFailure):
        await first_answer(fails, answers, 1)  # with_retries decides about real failures
    started = []

    async def third_time():
        started.append(1)
        return await (hangs() if len(started) == 1 else answers())

    assert await first_answer(hangs, third_time, 0.01, more=2) == "second" and len(started) == 2


async def test_when_a_model_hangs_the_next_one_is_asked_too_but_not_for_the_text(monkeypatch):
    monkeypatch.setattr(provider, "OTHER_MODEL_AFTER", 0.05)
    asked = []

    class Hanging:
        async def complete(self, model, messages, task, options):
            asked.append(model)
            await asyncio.sleep(0.3 if model == "main" else 0)
            return AIMessage(GOOD)

    llm = LlmClient(Hanging(), RateLimiter(1000), ModelChoice("main", "backup"))
    for task, models in (("route", ["main", "backup"]), ("verify", ["main", "backup"]), ("generate", ["main"])):
        asked.clear()
        await ask(llm, task)
        assert asked == models

    class RefusesThenHangs(Hanging):
        async def complete(self, model, messages, task, options):
            if model == "checker":
                asked.append(model)
                raise ProviderFailure(429)
            return await super().complete(model, messages, task, options)

    asked.clear()
    choice = ModelChoice("last", "", by_task={"verify": ("checker", "main")})
    await ask(LlmClient(RefusesThenHangs(), RateLimiter(1000), choice), "verify")
    assert asked == ["checker", "main", "last"]  # not "main" once more


async def test_a_model_that_was_silent_is_asked_after_the_others_for_a_while(monkeypatch):
    monkeypatch.setattr(provider, "OTHER_MODEL_AFTER", 0.05)
    asked = []

    class Silent:
        async def complete(self, model, messages, task, options):
            asked.append(model)
            await asyncio.sleep(0.3 if model == "careful" else 0)
            return AIMessage(GOOD)

    choice = ModelChoice("main", "", by_task={"verify": ("careful", "second"), "own_words": ("careful", "second")})
    llm = LlmClient(Silent(), RateLimiter(1000), choice)
    for task, models in (("verify", ["careful", "second"]), ("verify", ["second"]), ("own_words", ["careful", "second"])):
        asked.clear()
        await ask(llm, task)
        assert asked == models  # known of one task only
    monkeypatch.setattr(provider, "SILENT_SECONDS", 0.0)
    llm = LlmClient(Silent(), RateLimiter(1000), choice)
    await ask(llm, "verify")
    asked.clear()
    await ask(llm, "verify")
    assert asked == ["careful", "second"]  # its rest is over


async def test_slow_timeouts_are_not_retried_and_then_fail_fast():
    timeout = ProviderFailure(None, timed_out=True)
    llm, transport = client(timeout, timeout, thinking=True)
    for _ in range(2):
        with pytest.raises(ProviderUnavailableError):
            await ask(llm, "verify")
    assert [call[0] for call in transport.calls] == ["main", "backup"]


def test_extract_json_drops_reasoning():
    assert extract_json('<think>secret {"a":1}</think>```json\n{"b": 2}\n```') == '{"b": 2}'


def test_thinking_switch_per_model():
    assert thinking_options("nvidia/x", False)["chat_template_kwargs"] == {"enable_thinking": False}
    assert thinking_options("moonshotai/x", True)["chat_template_kwargs"] == {"thinking": True}
    assert thinking_options("thinkingmachines/x", False, 250) == {"reasoning_effort": "low"}
    assert thinking_options("thinkingmachines/x", True) == {}


def test_a_short_time_to_think_only_where_the_model_can_be_limited():
    assert thinking_options("nvidia/nemotron-x", False, 250) == {
        "chat_template_kwargs": {"enable_thinking": True}, "reasoning_budget": 250,
    }  # fmt: skip
    # Another model would reason without an end, so it does not reason at all.
    assert thinking_options("qwen/x", False, 250) == {"chat_template_kwargs": {"enable_thinking": False}}


async def test_real_transport_payload_and_no_reasoning_leak(caplog):
    seen = []

    def handler(request):
        seen.append(json.loads(request.content))
        message = {"role": "assistant", "content": GOOD, "reasoning_content": "PRIVATE THOUGHTS"}
        return httpx.Response(200, json={"id": "1", "object": "chat.completion", "created": 1, "model": "m",
                                         "choices": [{"index": 0, "finish_reason": "stop", "message": message}],
                                         "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}})

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    chat = NvidiaChat("http://llm.test/v1", SecretStr("SECRET-KEY"), http)
    llm = LlmClient(chat, RateLimiter(100), ModelChoice("nvidia/a", ""), thinking=True)
    with caplog.at_level("INFO"):
        result = await llm.structured("general_answer", {"message": "HELLO-CONTENT"}, GeneralAnswer)
        await llm.structured("generate", {"message": "x"}, GeneralAnswer)
    assert seen[0]["chat_template_kwargs"] == {"enable_thinking": False}
    assert seen[1]["chat_template_kwargs"] == {"enable_thinking": True}
    assert seen[0]["response_format"]["type"] == "json_schema" and seen[0]["temperature"] == 0
    assert "PRIVATE" not in repr(result)
    for secret in ("PRIVATE", "SECRET-KEY", "HELLO-CONTENT"):
        assert secret not in caplog.text


async def test_no_reasoning_and_a_shorter_wait_unless_asked_for():
    seen = []

    class Recorder:
        async def complete(self, model, messages, task, options):
            seen.append((task.thinking, task.timeout, task.budget))
            return AIMessage(GOOD)

    for thinking in (False, True):
        llm = LlmClient(Recorder(), RateLimiter(100), ModelChoice("main", ""), thinking=thinking)
        await llm.structured("generate", {"message": "x"}, GeneralAnswer)
        await llm.structured("verify", {"message": "x"}, GeneralAnswer)
    # Only the checker always gets a little time to think, because it overlooks too much without.
    assert seen == [(False, 45.0, 0), (False, 45.0, 250), (True, 120, 0), (True, 120, 0)]


@pytest.mark.parametrize(("status", "expected"), [(500, 500), (429, 429), (410, 410)])
async def test_real_transport_maps_errors(status, expected):
    http = httpx.AsyncClient(transport=httpx.MockTransport(lambda _: httpx.Response(status, json={})))
    chat = NvidiaChat("http://llm.test/v1", SecretStr("k"), http)
    from app.llm.provider import TASKS

    with pytest.raises(ProviderFailure) as failure:
        await chat.complete("m", [AIMessage("x")], TASKS["route"], {})
    assert failure.value.status == expected


async def test_a_reply_cut_off_at_the_token_limit_is_repaired_once():
    def reply(text, reason):
        message = {"role": "assistant", "content": text}
        return httpx.Response(200, json={
            "id": "x", "object": "chat.completion", "created": 1, "model": "m",
            "choices": [{"index": 0, "finish_reason": reason, "message": message}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        })

    async def run(*replies):
        steps = list(replies)
        http = httpx.AsyncClient(transport=httpx.MockTransport(lambda _: steps.pop(0)))
        chat = NvidiaChat("http://llm.test/v1", SecretStr("k"), http)
        return await ask(LlmClient(chat, RateLimiter(100), ModelChoice("nvidia/a", "")))

    assert (await run(reply('{"answer": "hi', "length"), reply(GOOD, "stop"))).answer == "hi"
    with pytest.raises(StructuredOutputError):
        await run(reply("{", "length"), reply("{", "length"))


def score(model, total, latency=1.0, failures=0.0, invented=False):
    return ModelScore(model, total, latency, failures, invented)


@pytest.mark.parametrize(
    ("nemotron", "kimi", "winner"),
    [
        (score(NEMOTRON, 80), score(KIMI, 90, 9.0), KIMI),  # clear winner despite latency
        (score(NEMOTRON, 90, 5.0), score(KIMI, 91, 2.0), KIMI),  # near tie: faster wins
        (score(NEMOTRON, 90, 1.05), score(KIMI, 91, 1.0), NEMOTRON),  # near tie, same speed
        (score(NEMOTRON, 95, failures=0.2), score(KIMI, 50), KIMI),
        (score(NEMOTRON, 50), score(KIMI, 95, invented=True), NEMOTRON),
        (score(NEMOTRON, 80, failures=0.1), score(KIMI, 50), NEMOTRON),  # exactly 10% is allowed
    ],
)
def test_selection_rules(nemotron, kimi, winner):
    chosen, fallback = select_model(nemotron, kimi, NEMOTRON)
    assert chosen == winner and {chosen, fallback} == {NEMOTRON, KIMI}


def test_both_disqualified():
    with pytest.raises(NoUsableModelError):
        select_model(score(NEMOTRON, 90, failures=0.5), score(KIMI, 90, invented=True), NEMOTRON)


def test_load_choice(tmp_path):
    path = tmp_path / "model_selection.json"
    no_others = {"llm_grading_model": "", "llm_checking_model": []}
    auto = Settings(_env_file=None, model_selection_path=path, llm_model="auto", **no_others)
    assert load_choice(auto).problem
    path.write_text(json.dumps({"winner": "w", "fallback": "f", "methods": {"w": "tool"}}), encoding="utf-8")
    assert load_choice(auto) == ModelChoice("w", "f", {"w": "tool"})
    explicit = Settings(_env_file=None, model_selection_path=path, llm_model="mine", **no_others | {"llm_checking_model": "strict, second"})
    assert load_choice(explicit).primary == "mine" and load_choice(explicit).by_task["verify"] == ("strict", "second")
    assert load_choice(explicit).by_task["choose_hadiths"] == ("mine", "second")
    assert load_choice(explicit).by_task["judge_objections"] == ("mine", "second")


@pytest.mark.parametrize(
    ("text", "language"),
    [("Sabr par hadith", "roman_ur"), ("What about patience?", "en"), ("صبر کے بارے میں حدیث", "ur"),
     ("ما حكم الصبر", "ar"), ("सब्र पर हदीस", "hi"), ("12 x 8", "en")],
)
def test_detect_language(text, language):
    assert detect_language(text) == language
