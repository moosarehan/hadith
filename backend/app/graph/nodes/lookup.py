"""Exact lookup from SQLite. A missing number is never replaced by a nearby one."""

import asyncio

from app.corpus.citations import parse_references
from app.graph.state import ChatState, GraphDeps
from app.notices import message


def _find(state: ChatState, deps: GraphDeps) -> list[str]:
    if state["target_ids"]:
        return state["target_ids"]
    references = parse_references(state["standalone_question"]).references
    enabled = deps.settings.enabled_collections
    return [i for r in references if r.collection in enabled for i in deps.store.find_ids(r)]


async def lookup(state: ChatState, deps: GraphDeps) -> dict:
    ids = await asyncio.to_thread(_find, state, deps)
    if not ids:
        text = message("reference_not_found", state["language"])
        return {"status": "not_found", "answer": [{"text": text, "hadith_ids": []}]}
    if state["explain"]:
        # "This was also narrated through another chain" cannot be explained without that hadith.
        known = deps.store.pointers
        ids = [i for found in ids for i in (found, known.get(found)) if i]
    return {"evidence_ids": list(dict.fromkeys(ids)), "status": "answered"}
