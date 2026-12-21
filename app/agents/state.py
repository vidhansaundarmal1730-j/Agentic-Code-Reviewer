from typing import Any, TypedDict

from app.schemas.findings import CodeFinding, CodeReviewResult


class ReviewState(TypedDict, total=False):
    """Shared state for the LangGraph review workflow."""

    # Input data
    pr_context: dict
    repo_root: str

    # Injected analysis components
    bug_reviewer: Any
    bandit_runner: Any
    semgrep_runner: Any
    aggregator: Any
    finding_policy: Any

    # Analysis results
    ai_findings: list[CodeFinding]
    bandit_findings: list[CodeFinding]
    semgrep_findings: list[CodeFinding]

    # Combined results
    all_findings: list[CodeFinding]
    review_result: CodeReviewResult

    # Workflow tracking
    errors: list[str]