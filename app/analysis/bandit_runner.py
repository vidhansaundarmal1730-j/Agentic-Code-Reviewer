
import json
import subprocess  # nosec B404
from pathlib import Path

from app.schemas.findings import (
    CodeFinding,
    FindingCategory,
    FindingSeverity,
    FindingSource,
)


class BanditRunnerError(Exception):
    """Raised when Bandit execution fails."""


class BanditRunner:
    """Run Bandit and convert results into CodeFinding objects."""

    def __init__(self, timeout: int = 120):
        self.timeout = timeout

    def scan(self, target: str | Path) -> list[CodeFinding]:
        target_path = Path(target)

        if not target_path.exists():
            raise BanditRunnerError(
                f"Scan target does not exist: {target_path}"
            )

        command = [
            "bandit",
            "-r",
            str(target_path),
            "-f",
            "json",
        ]

        try:
            process = subprocess.run(  # nosec B603
                command,
                capture_output=True,
                text=True,
                timeout=self.timeout,
                check=False,
            )

        except subprocess.TimeoutExpired as exc:
            raise BanditRunnerError(
                "Bandit scan timed out."
            ) from exc

        except OSError as exc:
            raise BanditRunnerError(
                "Could not execute Bandit."
            ) from exc

        if not process.stdout.strip():
            raise BanditRunnerError(
                "Bandit returned empty output."
            )

        try:
            report = json.loads(process.stdout)
        except json.JSONDecodeError as exc:
            raise BanditRunnerError(
                "Bandit returned invalid JSON."
            ) from exc

        findings = [
            self._convert_issue(issue)
            for issue in report.get("results", [])
        ]

        return findings

    @staticmethod
    def _convert_issue(issue: dict) -> CodeFinding:
        severity_mapping = {
            "LOW": FindingSeverity.LOW,
            "MEDIUM": FindingSeverity.MEDIUM,
            "HIGH": FindingSeverity.HIGH,
        }

        severity = severity_mapping.get(
            issue.get("issue_severity", "").upper(),
            FindingSeverity.LOW,
        )

        confidence = {
            "LOW": 0.50,
            "MEDIUM": 0.75,
            "HIGH": 0.95,
        }.get(
            issue.get("issue_confidence", "").upper(),
            0.50,
        )

        line_number = max(
            1,
            int(issue.get("line_number", 1)),
        )

        evidence = issue.get("code") or issue.get("issue_text", "")

        return CodeFinding(
            title=issue.get(
                "test_name",
                "Bandit security finding",
            ),
            category=FindingCategory.SECURITY,
            source=FindingSource.BANDIT,
            severity=severity,
            confidence=confidence,
            file_path=issue.get("filename", "unknown"),
            line_start=line_number,
            line_end=line_number,
            description=issue.get(
                "issue_text",
                "Security issue detected.",
            ),
            evidence=evidence,
            recommendation=(
                "Review and remediate this issue. "
                f"Reference: {issue.get('more_info', 'Bandit documentation')}"
            ),
            is_actionable=True,
        )
