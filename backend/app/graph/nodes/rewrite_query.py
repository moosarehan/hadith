import asyncio

from app.graph.nodes.route import MORE_QUERIES, searchable
from app.graph.state import ChatState, GraphDeps, asked
from app.llm.provider import StructuredOutputError
from app.llm.schemas import RewrittenQueries


async def rewrite_query(state: ChatState, deps: GraphDeps) -> dict:
    """New wording for the same question. Filters live in state, so they cannot be dropped."""
    data = {
        "question": asked(state),
        "earlier_queries": state["queries"],
        "still_missing": state["missing"],
    }
    count = {"rewrite_count": state["rewrite_count"] + 1}
    try:
        result = await deps.llm.structured("rewrite_query", data, RewrittenQueries)
    except StructuredOutputError:
        # The same queries still help: rejected hadiths are skipped, so new ones surface.
        return count
    words = await asyncio.to_thread(lambda: deps.store.vocabulary)
    new = {
        "en": result.query_en,
        "ur": searchable(result.query_ur, "ur", words) or result.query_en,
        "ar": searchable(result.query_ar, "ar", words),
        "more": [text.strip() for text in result.other_queries if text.strip()][:MORE_QUERIES],
    }
    return count | {"queries": [*state["queries"], new]}
