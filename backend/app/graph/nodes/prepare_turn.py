from app.graph.state import ChatState, GraphDeps, fresh_turn
from app.language import detect_language


async def prepare_turn(state: ChatState, deps: GraphDeps) -> dict:
    """The checkpointer also restores per-turn fields, so all of them are reset here."""
    question = state["messages"][-1].text
    return fresh_turn() | {
        "question": question,
        "standalone_question": question,
        "language": detect_language(question),
    }
