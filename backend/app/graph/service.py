"""Runs the graph for the API: per-conversation locking, streaming and history."""

import asyncio
import logging
import re
from collections.abc import AsyncIterator

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.graph.state import CompiledStateGraph

from app.api.schemas import AnswerOut, HadithOut, HistoryItem, StatementOut
from app.db.hadith_store import HadithStore
from app.errors import AppError, error_body
from app.notices import message as notice_text

logger = logging.getLogger(__name__)
RECURSION_LIMIT = 40
WORD_SECONDS = 0.035
TEXT_SECONDS = 3.0  # a long answer goes out faster, so that nobody waits for it
_END = ("", None)
# The nodes that settle which hadiths the answer will stand on.
_EVIDENCE_NODES = ("refine", "lookup")
_STATUS_AFTER = {
    "prepare_turn": "understanding",
    "route": "searching",
    "general_answer": "searching",
    "retrieve": "checking hadiths",
    "rewrite_query": "searching again",
    "refine": "writing",
    "generate": "verifying",
}


class ChatService:
    def __init__(self, graph: CompiledStateGraph, store: HadithStore) -> None:
        self._graph = graph
        self._store = store
        self._busy: set[str] = set()

    async def answer(self, conversation_id: str, message: str) -> AnswerOut:
        self._claim(conversation_id)
        try:
            state = await self._graph.ainvoke(_input(message), _config(conversation_id))
            return await asyncio.to_thread(self._to_answer, state["messages"][-1])
        finally:
            self._busy.discard(conversation_id)

    async def stream(
        self, conversation_id: str, message: str
    ) -> AsyncIterator[tuple[str, object]]:
        """Claim the conversation now, so a busy one fails before the response starts."""
        self._claim(conversation_id)
        events: asyncio.Queue[tuple[str, object]] = asyncio.Queue()
        # The task releases the claim even if the client never reads the stream.
        task = asyncio.create_task(self._produce(conversation_id, message, events))
        return _consume(events, task)

    async def _produce(
        self, conversation_id: str, message: str, events: asyncio.Queue[tuple[str, object]]
    ) -> None:
        try:
            reply: AIMessage | None = None
            language = "en"
            updates = self._graph.astream(
                _input(message), _config(conversation_id), stream_mode="updates"
            )
            async for update in updates:
                for node, change in update.items():
                    if node in _STATUS_AFTER:
                        events.put_nowait(("status", {"status": _STATUS_AFTER[node]}))
                    if node == "prepare_turn":
                        language = change["language"]
                    elif node in _EVIDENCE_NODES and change.get("evidence_ids"):
                        for event in await self._early_events(change, language):
                            events.put_nowait(event)
                    if node == "finalize":
                        reply = change["messages"][-1]
            if reply is None:
                raise RuntimeError("the graph finished without a reply")
            answer = await asyncio.to_thread(self._to_answer, reply)
            answer_events = _answer_events(answer)
            words = sum(name == "token" for name, _ in answer_events)
            pace = min(WORD_SECONDS, TEXT_SECONDS / max(words, 1))
            clock = asyncio.get_running_loop().time
            due = clock()
            for event in answer_events:
                events.put_nowait(event)
                if event[0] == "token":
                    # The text is finished and checked by now. Sent all at once it would appear in one
                    # block, so it goes out at a pace that the eye can follow. A sleep shorter than
                    # the clock's step (15 ms on Windows) does not wait at all, so a long answer
                    # sends a few words and then waits for all of them.
                    due += pace
                    if (wait := due - clock()) >= WORD_SECONDS:
                        await asyncio.sleep(wait)
        except AppError as exc:
            events.put_nowait(("error", error_body(exc.code, exc.message)["error"]))
        except Exception:
            logger.exception("streaming failed")
            body = error_body("internal_error", "Something went wrong")
            events.put_nowait(("error", body["error"]))
        finally:
            self._busy.discard(conversation_id)
            events.put_nowait(_END)

    async def _early_events(self, change: dict, language: str) -> list[tuple[str, object]]:
        """What can be read while the explanation is still being written and checked.

        Hadiths are stored text and notices are fixed sentences, so nothing here is the model's
        own wording. Both are sent again with the finished answer.
        """
        hadiths = await asyncio.to_thread(self._store.get_many, change["evidence_ids"])
        shown = [HadithOut.from_hadith(h).model_dump() for h in hadiths]
        events: list[tuple[str, object]] = [("hadiths", shown)]
        if keys := change.get("notices"):
            events.append(("notices", [notice_text(key, language) for key in dict.fromkeys(keys)]))
        return events

    async def history(self, conversation_id: str) -> list[HistoryItem]:
        snapshot = await self._graph.aget_state(_config(conversation_id))
        messages = snapshot.values.get("messages", [])
        return await asyncio.to_thread(self._to_history, messages)

    async def delete(self, conversation_id: str) -> None:
        self._claim(conversation_id)
        try:
            await self._graph.checkpointer.adelete_thread(conversation_id)
        finally:
            self._busy.discard(conversation_id)

    def _claim(self, conversation_id: str) -> None:
        if conversation_id in self._busy:
            raise AppError(409, "conversation_busy", "This conversation is still answering")
        self._busy.add(conversation_id)

    def _to_history(self, messages: list) -> list[HistoryItem]:
        return [
            HistoryItem(role="assistant", answer=self._to_answer(m))
            if isinstance(m, AIMessage)
            else HistoryItem(role="user", text=m.text)
            for m in messages
        ]

    def _to_answer(self, reply: AIMessage) -> AnswerOut:
        payload = reply.additional_kwargs["payload"]
        hadiths = self._store.get_many(payload["evidence_ids"])
        return AnswerOut(
            message_id=reply.id or "",
            route=payload["route"],
            status=payload["status"],
            answer=[
                StatementOut(text=s["text"], citations=s["hadith_ids"]) for s in payload["answer"]
            ],
            hadiths=[HadithOut.from_hadith(h) for h in hadiths],
            # Answers that were saved before this field existed do not have it.
            more_hadiths=[
                HadithOut.from_hadith(h) for h in self._store.get_many(payload.get("more_ids", []))
            ],
            notices=payload["notices"],
        )


def _input(message: str) -> dict:
    return {"messages": [HumanMessage(message)]}


def _config(conversation_id: str) -> dict:
    return {"configurable": {"thread_id": conversation_id}, "recursion_limit": RECURSION_LIMIT}


def _answer_events(answer: AnswerOut) -> list[tuple[str, object]]:
    """Built only from the final, verified reply."""
    events: list[tuple[str, object]] = []
    for number, statement in enumerate(answer.answer):
        for piece in re.findall(r"\s*\S+\s*", statement.text):
            events.append(("token", {"statement": number, "text": piece}))
    events.append(("hadiths", [hadith.model_dump() for hadith in answer.hadiths]))
    events.append(("notices", answer.notices))
    events.append(("done", answer.model_dump()))
    return events


async def _consume(
    events: asyncio.Queue[tuple[str, object]], task: asyncio.Task
) -> AsyncIterator[tuple[str, object]]:
    try:
        while (event := await events.get()) != _END:
            yield event
    finally:
        task.cancel()  # a no-op when finished; stops the work if the client left
