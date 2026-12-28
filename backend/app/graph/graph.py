"""Wiring only. Every loop is bounded by a counter checked here, in code."""

from functools import partial

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.graph.nodes.contextualize import contextualize
from app.graph.nodes.evidence_only import evidence_only
from app.graph.nodes.finalize import finalize
from app.graph.nodes.general_answer import general_answer
from app.graph.nodes.generate import chances, generate
from app.graph.nodes.grade_documents import grade_documents
from app.graph.nodes.lookup import lookup
from app.graph.nodes.not_found import not_found
from app.graph.nodes.prepare_turn import prepare_turn
from app.graph.nodes.refine import refine
from app.graph.nodes.retrieve import retrieve
from app.graph.nodes.rewrite_query import rewrite_query
from app.graph.nodes.route import route
from app.graph.nodes.verify import verify
from app.graph.state import ChatState, GraphDeps

NODES = (
    prepare_turn, contextualize, route, lookup, general_answer, retrieve, grade_documents,
    rewrite_query, refine, generate, verify, not_found, evidence_only, finalize,
)


def after_contextualize(state: ChatState) -> str:
    return "finalize" if state["status"] == "needs_clarification" else "route"


def after_route(state: ChatState) -> str:
    return {"exact_lookup": "lookup", "general": "general_answer"}.get(state["route"], "retrieve")


def after_lookup(state: ChatState) -> str:
    return "generate" if state["explain"] and state["evidence_ids"] else "finalize"


def after_general(state: ChatState) -> str:
    return "finalize" if state["status"] == "general" else "retrieve"


def after_grading(state: ChatState, max_rewrites: int) -> str:
    if state["retrieval_state"] == "correct":
        return "refine"
    if state["rewrite_count"] < max_rewrites:
        return "rewrite_query"
    return "refine" if state["kept_ids"] else "not_found"


def after_verify(state: ChatState, max_regenerations: int) -> str:
    if state["verification"]["passed"]:
        return "finalize"
    limit = chances(state, max_regenerations, state["verification"]["only_some"])
    return "generate" if state["regeneration_count"] < limit else "evidence_only"


def build_graph(deps: GraphDeps, checkpointer: BaseCheckpointSaver) -> CompiledStateGraph:
    builder = StateGraph(ChatState)
    for node in NODES:
        builder.add_node(node.__name__, partial(node, deps=deps))
    grading = partial(after_grading, max_rewrites=deps.settings.max_rewrites)
    verifying = partial(after_verify, max_regenerations=deps.settings.max_regenerations)
    builder.add_edge(START, "prepare_turn")
    builder.add_edge("prepare_turn", "contextualize")
    builder.add_conditional_edges("contextualize", after_contextualize, ["route", "finalize"])
    builder.add_conditional_edges("route", after_route, ["lookup", "general_answer", "retrieve"])
    builder.add_conditional_edges("lookup", after_lookup, ["generate", "finalize"])
    builder.add_conditional_edges("general_answer", after_general, ["retrieve", "finalize"])
    builder.add_edge("retrieve", "grade_documents")
    builder.add_conditional_edges(
        "grade_documents", grading, ["refine", "rewrite_query", "not_found"]
    )
    builder.add_edge("rewrite_query", "retrieve")
    builder.add_edge("refine", "generate")
    builder.add_edge("generate", "verify")
    builder.add_conditional_edges("verify", verifying, ["finalize", "generate", "evidence_only"])
    builder.add_edge("not_found", "finalize")
    builder.add_edge("evidence_only", "finalize")
    builder.add_edge("finalize", END)
    return builder.compile(checkpointer=checkpointer)
