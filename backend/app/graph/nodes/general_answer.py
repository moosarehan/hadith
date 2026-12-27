"""Non-religious replies from the model itself, with a way back to retrieval."""

from app.corpus.citations import parse_references
from app.graph.state import ChatState, GraphDeps
from app.language import LANGUAGE_NAMES, foreign_words
from app.llm.schemas import GeneralAnswer


async def general_answer(state: ChatState, deps: GraphDeps) -> dict:
    language, question = state["language"], state["standalone_question"]
    data: dict = {"message": question, "answer_language": LANGUAGE_NAMES[language]}
    result = await deps.llm.structured("general_answer", data, GeneralAnswer)
    if foreign := foreign_words(result.answer, language, allowed=question):
        # Mostly a slip of the model. Only a question such as "water in Chinese?" needs them.
        data["foreign_words"] = foreign
        result = await deps.llm.structured("general_answer", data, GeneralAnswer)
    text = result.answer.strip()
    if result.needs_retrieval or not text or parse_references(text).references:
        return {"route": "hadith_topic"}
    return {"status": "general", "answer": [{"text": text, "hadith_ids": []}]}
