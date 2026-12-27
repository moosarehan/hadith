from app.graph.intent import wants_explanation
from app.graph.state import ChatState, GraphDeps, fresh_turn
from app.language import detect_language, requested_language, says_no_language


async def prepare_turn(state: ChatState, deps: GraphDeps) -> dict:
    """The checkpointer also restores per-turn fields, so all of them are reset here."""
    question = state["messages"][-1].text
    before = state.get("language")
    language = requested_language(question, alone=wants_explanation(question))
    if language is None and before and says_no_language(question):
        language = before  # "hadith 4" goes on in the language of the conversation
    return fresh_turn() | {
        "question": question,
        "standalone_question": question,
        "language": language or detect_language(question),
    }
