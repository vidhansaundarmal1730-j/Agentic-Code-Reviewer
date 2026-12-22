import asyncio
import logging
from pathlib import Path

from app.agents.bug_reviewer import BugReviewer, BugReviewerError
from app.agents.state import ReviewState
from app.analysis.bandit_runner import BanditRunner
from app.analysis.finding_aggregator import FindingAggregator
from app.analysis.finding_policy import FindingPolicy
from app.analysis.semgrep_runner import SemgrepRunner

logger = logging.getLogger(__name__)


async def bug_analysis_node(state: ReviewState) -> dict:
    """Run Gemini bug analysis without blocking static analysis."""

    reviewer = state.get("bug_reviewer") or BugReviewer()

    try:
        result = await reviewer.review(state["pr_context"])

        return {
            "ai_findings": result.findings,
            "errors": [],
        }

    except BugReviewerError as exc:
        logger.warning(
            "Gemini analysis unavailable; continuing with static analysis: %s",
            exc,
        )

        return {
            "ai_findings": [],
            "errors": [f"AI analysis unavailable: {exc}"],
        }


async def bandit_analysis_node(state: ReviewState) -> dict:
    """Run Bandit security analysis on changed Python files."""

    runner = state.get("bandit_runner") or BanditRunner()
    repo_root = Path(state["repo_root"]).resolve()

    findings = []

    for file_data in state["pr_context"].get("files", []):
        target = (repo_root / file_data["filename"]).resolve()

        if not target.is_relative_to(repo_root):
            raise ValueError("Invalid file path detected.")

        if not target.is_file() or target.suffix.lower() != ".py":
            continue

        file_findings = await asyncio.to_thread(
            runner.scan,
            target,
        )

        findings.extend(
            finding
            for finding in file_findings
            if any(
                finding.line_start <= line["line_number"] <= finding.line_end
                for line in file_data.get("added_lines", [])
            )
        )

    return {
        "bandit_findings": findings,
    }


async def semgrep_analysis_node(state: ReviewState) -> dict:
    """Run Semgrep analysis on changed files."""

    runner = state.get("semgrep_runner") or SemgrepRunner()
    repo_root = Path(state["repo_root"]).resolve()

    findings = []

    for file_data in state["pr_context"].get("files", []):
        target = (repo_root / file_data["filename"]).resolve()

        if not target.is_relative_to(repo_root):
            raise ValueError("Invalid file path detected.")

        if not target.is_file():
            continue

        file_findings = await asyncio.to_thread(
            runner.scan,
            target,
        )

        findings.extend(
            finding
            for finding in file_findings
            if any(
                finding.line_start <= line["line_number"] <= finding.line_end
                for line in file_data.get("added_lines", [])
            )
        )

    return {
        "semgrep_findings": findings,
    }


def aggregation_node(state: ReviewState) -> dict:
    """Combine findings and preserve analysis warnings."""

    aggregator = state.get("aggregator") or FindingAggregator()
    policy = state.get("finding_policy") or FindingPolicy()

    all_findings = (
        state.get("ai_findings", [])
        + state.get("bandit_findings", [])
        + state.get("semgrep_findings", [])
    )

    filtered_findings = policy.filter_findings(all_findings)

    result = aggregator.aggregate(
        filtered_findings,
        repo_root=state.get("repo_root"),
    )

    errors = state.get("errors", [])

    if errors:
        result.summary += " Partial review: " + " ".join(errors)

    return {
        "all_findings": result.findings,
        "review_result": result,
    }
