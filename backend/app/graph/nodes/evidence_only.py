from app.graph.state import ChatState, GraphDeps


async def evidence_only(state: ChatState, deps: GraphDeps) -> dict:
    """Withhold the failed draft and show only the hadiths."""
    notices = [key for key in state["notices"] if key != "partly_verified"]
    if "busy" not in notices:  # that notice says why already
        notices.append("evidence_only")
    return {"status": "evidence_only", "draft": [], "answer": [], "notices": notices}
