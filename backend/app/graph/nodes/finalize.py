"""Attach notices and save the reply. Hadith text itself is never stored in the state."""

import asyncio
import uuid

from langchain_core.messages import AIMessage

from app.graph.state import ChatState, GraphDeps, is_ruling
from app.notices import FABRICATED, has_fabricated, message, rests_only_on_weak


def _shown(state: ChatState) -> tuple[list[str], list[str]]:
    """The hadiths beside the answer, and those behind "show more".

    The writer reads every chosen hadith closely and leaves out what does not answer the question. So one that
    it did not use in any draft goes to the others, unless the user named the hadiths.
    """
    evidence, more = state["evidence_ids"], state["more_ids"]
    if not state["answer"] or state["route"] == "exact_lookup":
        return evidence, more
    used = [i for i in evidence if i in state["used_ids"]]
    return (used, [i for i in evidence if i not in used] + more) if used else (evidence, more)


async def finalize(state: ChatState, deps: GraphDeps) -> dict:
    language = state["language"]
    shown, more = _shown(state)
    hadiths = await asyncio.to_thread(deps.store.get_many, shown)
    labels = {h.hadith_id: h.citation_label for h in hadiths}
    answer = list(state["answer"])
    keys = list(state["notices"])
    if "related_only" in keys and answer:
        answer.insert(0, {"text": message("related_only", language), "hadith_ids": []})
    if is_ruling(state):
        keys.append("not_a_ruling")
    # A strong hadith that is shown but never cited does not support the answer.
    cited = {hadith_id for statement in answer for hadith_id in statement["hadith_ids"]}
    if rests_only_on_weak([h for h in hadiths if h.hadith_id in cited] or hadiths):
        keys.append("only_weak")
        if answer:
            answer.append({"text": message("only_weak", language), "hadith_ids": []})
    notices = [message(key, language) for key in dict.fromkeys(keys)]
    if has_fabricated(hadiths):
        notices.insert(0, FABRICATED)
    payload = {
        "route": state["route"] or "general",
        "status": state["status"],
        "answer": answer,
        "evidence_ids": shown,
        "more_ids": more,
        "notices": notices,
        "notice_keys": keys,
        # Later turns count the hadiths of this conversation from these fields (app/graph/memory.py).
        "follow_up": state["follow_up"],
        "question_number": state["question_number"],
    }
    lines = [
        " ".join([s["text"], *(f"[{labels[i]}]" for i in s["hadith_ids"])]) for s in answer
    ] or [f"[{label}]" for label in labels.values()]
    reply = AIMessage("\n".join(lines), id=str(uuid.uuid4()), additional_kwargs={"payload": payload})
    return {"messages": [reply], "answer": answer}
