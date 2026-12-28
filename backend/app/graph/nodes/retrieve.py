import asyncio

from app.graph.state import ChatState, GraphDeps
from app.retrieval.filters import SearchFilters, SearchQueries


def _build_filters(state: ChatState, deps: GraphDeps) -> tuple[SearchFilters, list[str]]:
    wanted = state["filters"]
    enabled = deps.settings.enabled_collections
    notices: list[str] = []
    collections = tuple(c for c in enabled if not wanted["collections"] or c in wanted["collections"])
    if not collections:
        notices.append("collection_unavailable")
    books = None
    if wanted["chapter"] and collections:
        books = tuple(deps.store.find_books(wanted["chapter"], collections)) or None
        if books is None:
            notices.append("chapter_unknown")
    filters = SearchFilters(
        collections=collections,
        books=books,
        authenticity=tuple(wanted["authenticity"]) or None,
        excluded_ids=tuple(state["rejected_ids"]),
    )
    return filters, notices


async def retrieve(state: ChatState, deps: GraphDeps) -> dict:
    filters, notices = await asyncio.to_thread(_build_filters, state, deps)
    latest = state["queries"][-1]
    queries = SearchQueries(
        latest["en"],
        latest["ur"],
        tuple(latest["asked"]),
        tuple((known["ar"], known["en"]) for known in latest.get("more", ())),
        tuple(latest.get("topic", ())),
        state["meaning"],
    )
    result = await deps.retriever.search(queries, filters)
    if not result.semantic_available:
        notices.append("keyword_only")
    kept = set(state["kept_ids"])
    return {
        "candidate_ids": [i for i in result.hadith_ids if i not in kept],
        "other_ids": list(dict.fromkeys([*state["other_ids"], *result.other_ids])),
        "notices": list(dict.fromkeys(state["notices"] + notices)),
    }
