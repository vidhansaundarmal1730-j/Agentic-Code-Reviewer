import logging
from pathlib import Path

from app.agents.bug_reviewer import BugReviewer
from app.agents.graph import build_review_graph
from app.analysis.bandit_runner import BanditRunner
from app.analysis.finding_aggregator import FindingAggregator
from app.analysis.semgrep_runner import SemgrepRunner
from app.schemas.findings import CodeFinding, CodeReviewResult

logger = logging.getLogger(__name__)


class ReviewServiceError(Exception):
    """Raised when the code review pipeline fails."""


class ReviewService:
    """Coordinate AI and static analysis using LangGraph."""

    def __init__(
        self,
        bug_reviewer: BugReviewer | None = None,
        bandit_runner: BanditRunner | None = None,
        semgrep_runner: SemgrepRunner | None = None,
        aggregator: FindingAggregator | None = None,
    ):
        self.bug_reviewer = bug_reviewer or BugReviewer()
        self.bandit_runner = bandit_runner or BanditRunner()
        self.semgrep_runner = semgrep_runner or SemgrepRunner()
        self.aggregator = aggregator or FindingAggregator()

        self.graph = build_review_graph()

    async def review(
        self,
        pr_context: dict,
        repo_root: str | Path,
    ) -> CodeReviewResult:
        """Run the LangGraph pull request review workflow."""

        root = Path(repo_root).resolve()

        if not root.is_dir():
            raise ReviewServiceError(
                f"Repository directory does not exist: {root}"
            )

        try:
            # Validate every changed file before running the graph.
            for file_data in pr_context.get("files", []):
                target = (root / file_data["filename"]).resolve()

                if not target.is_relative_to(root):
                    raise ReviewServiceError(
                        "PR contains an invalid file path."
                    )

            initial_state = {
                "pr_context": pr_context,
                "repo_root": str(root),
                "bug_reviewer": self.bug_reviewer,
                "bandit_runner": self.bandit_runner,
                "semgrep_runner": self.semgrep_runner,
                "aggregator": self.aggregator,
                "finding_policy": None
            }

            final_state = await self.graph.ainvoke(initial_state)

            return final_state["review_result"]

        except ReviewServiceError:
            raise

        except Exception as exc:
            logger.exception(
                "Pull request review pipeline failed"
            )

            raise ReviewServiceError(
                f"The pull request review pipeline failed: "
                f"{type(exc).__name__}: {exc}"
            ) from exc

    @staticmethod
    def _filter_added_line_findings(
        findings: list[CodeFinding],
        file_data: dict,
    ) -> list[CodeFinding]:
        """Keep findings that overlap lines added in this PR."""

        added_lines = {
            line["line_number"]
            for line in file_data.get("added_lines", [])
        }

        return [
            finding
            for finding in findings
            if any(
                finding.line_start <= line <= finding.line_end
                for line in added_lines
            )
        ]