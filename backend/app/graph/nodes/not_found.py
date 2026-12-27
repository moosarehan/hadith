from app.graph.state import ChatState, GraphDeps
from app.notices import message


async def not_found(state: ChatState, deps: GraphDeps) -> dict:
    text = message("not_found", state["language"])
    return {
        "status": "not_found",
        "answer": [{"text": text, "hadith_ids": []}],
        "evidence_ids": [],
    }
