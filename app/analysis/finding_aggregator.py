import re
from pathlib import Path

from app.schemas.findings import (
    CodeFinding,
    CodeReviewResult,
    FindingCategory,
    FindingSeverity,
)


class FindingAggregator:
    """Combine findings from multiple code analysis tools."""

    SEVERITY_ORDER = {
        FindingSeverity.CRITICAL: 4,
        FindingSeverity.HIGH: 3,
        FindingSeverity.MEDIUM: 2,
        FindingSeverity.LOW: 1,
    }

    def aggregate(
        self,
        findings: list[CodeFinding],
        repo_root: str | Path | None = None,
    ) -> CodeReviewResult:
        """Normalize, deduplicate, and combine findings."""

        normalized_findings = [
            self._normalize_finding(finding, repo_root)
            for finding in findings
        ]

        unique_findings: list[CodeFinding] = []

        for finding in normalized_findings:
            duplicate_index = self._find_duplicate(
                finding,
                unique_findings,
            )

            if duplicate_index is None:
                unique_findings.append(finding)
            else:
                unique_findings[duplicate_index] = (
                    self._merge_findings(
                        unique_findings[duplicate_index],
                        finding,
                    )
                )

        return CodeReviewResult(
            findings=unique_findings,
            summary=(
                f"Reviewed {len(findings)} findings. "
                f"Retained {len(unique_findings)} unique findings."
            ),
        )

    @staticmethod
    def _normalize_finding(
        finding: CodeFinding,
        repo_root: str | Path | None,
    ) -> CodeFinding:
        """Normalize file paths and source attribution."""

        file_path = finding.file_path.replace("\\", "/")

        if repo_root is not None:
            root = Path(repo_root).resolve()
            candidate = Path(file_path)

            if candidate.is_absolute():
                try:
                    file_path = candidate.resolve().relative_to(
                        root
                    ).as_posix()
                except ValueError:
                    file_path = candidate.as_posix()

        sources = list(
            dict.fromkeys([finding.source, *finding.sources])
        )

        return finding.model_copy(
            update={
                "file_path": file_path,
                "sources": sources,
            }
        )

    @staticmethod
    def _is_unsafe_eval_finding(
        finding: CodeFinding,
    ) -> bool:
        """Identify findings specifically related to unsafe eval usage."""

        searchable_text = " ".join(
            [
                finding.title,
                finding.description,
                finding.evidence,
                finding.recommendation,
            ]
        ).lower()

        return bool(
            re.search(r"\beval\s*\(", searchable_text)
            or "eval-detected" in searchable_text
            or "b307" in searchable_text
        )

    @classmethod
    def _find_duplicate(
        cls,
        candidate: CodeFinding,
        existing_findings: list[CodeFinding],
    ) -> int | None:
        """Find duplicates without merging unrelated issues."""

        for index, existing in enumerate(existing_findings):
            same_file = (
                candidate.file_path == existing.file_path
            )

            overlapping_lines = (
                candidate.line_start <= existing.line_end
                and existing.line_start <= candidate.line_end
            )

            same_category = (
                candidate.category == existing.category
            )

            same_title = (
                candidate.title.strip().lower()
                == existing.title.strip().lower()
            )

            same_unsafe_eval_issue = (
                cls._is_unsafe_eval_finding(candidate)
                and cls._is_unsafe_eval_finding(existing)
            )

            same_issue = (
                (same_category and same_title)
                or same_unsafe_eval_issue
            )

            if same_file and overlapping_lines and same_issue:
                return index

        return None

    def _merge_findings(
        self,
        first: CodeFinding,
        second: CodeFinding,
    ) -> CodeFinding:
        """Merge duplicate findings while preserving stronger evidence."""

        severity = max(
            first.severity,
            second.severity,
            key=lambda item: self.SEVERITY_ORDER[item],
        )

        confidence = max(
            first.confidence,
            second.confidence,
        )

        merged_sources = list(
            dict.fromkeys(
                [
                    first.source,
                    *first.sources,
                    second.source,
                    *second.sources,
                ]
            )
        )

        category = first.category

        if (
            self._is_unsafe_eval_finding(first)
            and self._is_unsafe_eval_finding(second)
            and (
                first.category == FindingCategory.SECURITY
                or second.category == FindingCategory.SECURITY
            )
        ):
            category = FindingCategory.SECURITY

        return first.model_copy(
            update={
                "category": category,
                "severity": severity,
                "confidence": confidence,
                "line_start": min(
                    first.line_start,
                    second.line_start,
                ),
                "line_end": max(
                    first.line_end,
                    second.line_end,
                ),
                "is_actionable": (
                    first.is_actionable or second.is_actionable
                ),
                "sources": merged_sources,
            }
        )
