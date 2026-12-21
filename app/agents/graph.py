from langgraph.graph import END, START, StateGraph

from app.agents.nodes import (
    aggregation_node,
    bandit_analysis_node,
    bug_analysis_node,
    semgrep_analysis_node,
)
from app.agents.state import ReviewState


def build_review_graph():
    """Build and compile the LangGraph code review workflow."""

    workflow = StateGraph(ReviewState)

    workflow.add_node("bug_analysis", bug_analysis_node)
    workflow.add_node("bandit_analysis", bandit_analysis_node)
    workflow.add_node("semgrep_analysis", semgrep_analysis_node)
    workflow.add_node("aggregate", aggregation_node)

    workflow.add_edge(START, "bug_analysis")

    # Run Bandit and Semgrep in parallel.
    workflow.add_edge("bug_analysis", "bandit_analysis")
    workflow.add_edge("bug_analysis", "semgrep_analysis")

    # Aggregate after both analysis branches finish.
    workflow.add_edge("bandit_analysis", "aggregate")
    workflow.add_edge("semgrep_analysis", "aggregate")

    workflow.add_edge("aggregate", END)

    return workflow.compile()