
import json
import subprocess  # nosec B404
from pathlib import Path

from app.schemas.findings import (
    CodeFinding,
    FindingCategory,
    FindingSeverity,
    FindingSource,
)


class SemgrepRunnerError(Exception):
    """Raised when Semgrep execution fails."""


class SemgrepRunner:
    """Run Semgrep and convert results into CodeFinding objects."""

    def __init__(self, timeout: int = 120):
        self.timeout = timeout

    def scan(self, target: str | Path) -> list[CodeFinding]:
        target_path = Path(target)

        if not target_path.exists():
            raise SemgrepRunnerError(
                f"Scan target does not exist: {target_path}"
            )

        command = [
            "semgrep",
            "scan",
            "--config",
            "auto",
            "--json",
            str(target_path),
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
            raise SemgrepRunnerError(
                "Semgrep scan timed out."
            ) from exc

        except OSError as exc:
            raise SemgrepRunnerError(
                "Could not execute Semgrep."
            ) from exc

        if not process.stdout.strip():
            raise SemgrepRunnerError(
                "Semgrep returned empty output."
            )

        try:
            report = json.loads(process.stdout)
        except json.JSONDecodeError as exc:
            raise SemgrepRunnerError(
                "Semgrep returned invalid JSON."
            ) from exc

        if report.get("errors"):
            raise SemgrepRunnerError(
                "Semgrep reported scan errors."
            )

        return [
            self._convert_issue(issue)
            for issue in report.get("results", [])
        ]

    @staticmethod
    def _convert_issue(issue: dict) -> CodeFinding:
        extra = issue.get("extra", {})

        severity_mapping = {
            "INFO": FindingSeverity.LOW,
            "WARNING": FindingSeverity.MEDIUM,
            "ERROR": FindingSeverity.HIGH,
        }

        severity = severity_mapping.get(
            extra.get("severity", "").upper(),
            FindingSeverity.MEDIUM,
        )

        metadata = extra.get("metadata", {})
        confidence_value = metadata.get("confidence", "MEDIUM")

        confidence_mapping = {
            "LOW": 0.50,
            "MEDIUM": 0.75,
            "HIGH": 0.95,
        }

        confidence = confidence_mapping.get(
            str(confidence_value).upper(),
            0.75,
        )

        start_line = max(
            1,
            int(issue.get("start", {}).get("line", 1)),
        )

        end_line = max(
            start_line,
            int(issue.get("end", {}).get("line", start_line)),
        )

        message = extra.get(
            "message",
            "Potential code issue detected.",
        )

        return CodeFinding(
            title=issue.get(
                "check_id",
                "Semgrep finding",
            ),
            category=FindingCategory.SECURITY,
            source=FindingSource.SEMGREP,
            severity=severity,
            confidence=confidence,
            file_path=issue.get("path", "unknown"),
            line_start=start_line,
            line_end=end_line,
            description=message,
            evidence=extra.get("lines", message),
            recommendation=(
                "Review the flagged code and follow the remediation "
                "guidance for this Semgrep rule."
            ),
            is_actionable=True,
        )
