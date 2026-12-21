import asyncio
import logging
from pathlib import Path

from app.agents.bug_reviewer import BugReviewer
from app.analysis.bandit_runner import BanditRunner
from app.analysis.finding_aggregator import FindingAggregator
from app.analysis.semgrep_runner import SemgrepRunner
from app.schemas.findings import CodeFinding, CodeReviewResult

logger = logging.getLogger(__name__)


class ReviewServiceError(Exception):
    """Raised when the code review pipeline fails."""


class ReviewService:
    """Coordinate AI and static analysis for a pull request."""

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

    async def review(
        self,
        pr_context: dict,
        repo_root: str | Path,
    ) -> CodeReviewResult:
        """Run Gemini, Bandit, and Semgrep on changed PR files."""

        root = Path(repo_root).resolve()

        if not root.is_dir():
            raise ReviewServiceError(
                f"Repository directory does not exist: {root}"
            )

        try:
            ai_result = await self.bug_reviewer.review(pr_context)

            static_findings: list[CodeFinding] = []

            for file_data in pr_context.get("files", []):
                relative_path = Path(file_data["filename"])
                target = (root / relative_path).resolve()

                if not target.is_relative_to(root):
                    raise ReviewServiceError(
                        "PR contains an invalid file path."
                    )

                if not target.is_file():
                    continue

                if target.suffix.lower() == ".py":
                    bandit_findings = await asyncio.to_thread(
                        self.bandit_runner.scan,
                        target,
                    )

                    static_findings.extend(
                        self._filter_added_line_findings(
                            bandit_findings,
                            file_data,
                        )
                    )

                semgrep_findings = await asyncio.to_thread(
                    self.semgrep_runner.scan,
                    target,
                )

                static_findings.extend(
                    self._filter_added_line_findings(
                        semgrep_findings,
                        file_data,
                    )
                )

            all_findings = ai_result.findings + static_findings

            return self.aggregator.aggregate(
                all_findings,
                repo_root=root,
            )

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

        filtered_findings = []

        for finding in findings:
            overlaps_added_line = any(
                finding.line_start <= line <= finding.line_end
                for line in added_lines
            )

            if overlaps_added_line:
                filtered_findings.append(finding)

        return filtered_findings