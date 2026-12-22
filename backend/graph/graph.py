"""
graph/graph.py
──────────────
Predefined, non-self-modifying LangGraph StateGraph for Contract Review.

End-to-End Flow (BRD §6):
  Secure Intake Node
    → Clause Segmentation Node
    → Legal Retrieval Node
    → Deviation Analysis Node
    → Obligation Extraction Node
    → Validation Node
    → Counsel Review Node (Human-in-the-Loop interrupt)
    → Reporting Node (only if APPROVED)

Exception / Failure Paths:
  • Any intake, segmentation, retrieval, model, or validation failure routes
    to Manual Review Path (no crash, no unvalidated report).
  • Counsel rejection ends workflow without invoking Reporting Node.
"""

from __future__ import annotations

import sqlite3

from langgraph.checkpoint.memory import MemorySaver  # type: ignore
from langgraph.graph import END, START, StateGraph  # type: ignore

from backend.graph.nodes.clause_segmentation import clause_segmentation_node
from backend.graph.nodes.counsel_review import counsel_review_node
from backend.graph.nodes.deviation_analysis import deviation_analysis_node
from backend.graph.nodes.legal_retrieval import legal_retrieval_node
from backend.graph.nodes.manual_review import manual_review_node
from backend.graph.nodes.obligation_extraction import obligation_extraction_node
from backend.graph.nodes.reporting import reporting_node
from backend.graph.nodes.secure_intake import secure_intake_node
from backend.graph.nodes.validation import validation_node
from backend.graph.state import ContractReviewState


def _route_or_manual(next_node: str):
    """Return a router function that sends errors/exceptions to manual_review."""
    def _router(state: ContractReviewState) -> str:
        if state.get("route_to_manual_review"):
            return "manual_review"
        return next_node
    return _router


def _route_after_validation(state: ContractReviewState) -> str:
    if state.get("validation_status") == "PASS":
        return "counsel_review"
    return "manual_review"


def _route_after_counsel(state: ContractReviewState) -> str:
    if state.get("counsel_decision") == "APPROVED":
        return "reporting"
    return END


def build_contract_review_graph(checkpointer=None):
    """
    Build and compile the predefined 8-node Contract Review LangGraph.

    Args:
        checkpointer: LangGraph checkpointer (defaults to in-memory MemorySaver,
                      required for human-in-the-loop interrupt/resume).
    """
    builder = StateGraph(ContractReviewState)

    # Register all 8 mandatory nodes + controlled manual review path
    builder.add_node("secure_intake", secure_intake_node)
    builder.add_node("clause_segmentation", clause_segmentation_node)
    builder.add_node("legal_retrieval", legal_retrieval_node)
    builder.add_node("deviation_analysis", deviation_analysis_node)
    builder.add_node("obligation_extraction", obligation_extraction_node)
    builder.add_node("validation", validation_node)
    builder.add_node("counsel_review", counsel_review_node)
    builder.add_node("reporting", reporting_node)
    builder.add_node("manual_review", manual_review_node)

    # Entry
    builder.add_edge(START, "secure_intake")

    # Controlled sequential routing with exception paths
    builder.add_conditional_edges(
        "secure_intake",
        _route_or_manual("clause_segmentation"),
        {"clause_segmentation": "clause_segmentation", "manual_review": "manual_review"},
    )
    builder.add_conditional_edges(
        "clause_segmentation",
        _route_or_manual("legal_retrieval"),
        {"legal_retrieval": "legal_retrieval", "manual_review": "manual_review"},
    )
    builder.add_conditional_edges(
        "legal_retrieval",
        _route_or_manual("deviation_analysis"),
        {"deviation_analysis": "deviation_analysis", "manual_review": "manual_review"},
    )
    builder.add_conditional_edges(
        "deviation_analysis",
        _route_or_manual("obligation_extraction"),
        {"obligation_extraction": "obligation_extraction", "manual_review": "manual_review"},
    )
    builder.add_conditional_edges(
        "obligation_extraction",
        _route_or_manual("validation"),
        {"validation": "validation", "manual_review": "manual_review"},
    )
    builder.add_conditional_edges(
        "validation",
        _route_after_validation,
        {"counsel_review": "counsel_review", "manual_review": "manual_review"},
    )
    builder.add_conditional_edges(
        "counsel_review",
        _route_after_counsel,
        {"reporting": "reporting", END: END},
    )

    builder.add_edge("reporting", END)
    builder.add_edge("manual_review", END)

    if checkpointer is None:
        try:
            from langgraph.checkpoint.sqlite import SqliteSaver  # type: ignore

            conn = sqlite3.connect("checkpoints.db", check_same_thread=False)
            checkpointer = SqliteSaver(conn)
        except Exception:
            checkpointer = MemorySaver()

    return builder.compile(checkpointer=checkpointer)

