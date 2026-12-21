
import json
import subprocess
from unittest.mock import patch

import pytest

from app.analysis.semgrep_runner import (
    SemgrepRunner,
    SemgrepRunnerError,
)
from app.schemas.findings import FindingCategory, FindingSeverity


@pytest.fixture
def sample_semgrep_issue():
    return {
        "check_id": "python.lang.security.audit.hardcoded-password",
        "path": "app/example.py",
        "start": {"line": 15},
        "end": {"line": 15},
        "extra": {
            "message": "Possible hardcoded password.",
            "severity": "ERROR",
            "lines": "password = 'secret123'",
            "metadata": {"confidence": "HIGH"},
        },
    }


def test_scan_returns_empty_list_when_no_issues(tmp_path):
    target = tmp_path / "example.py"
    target.write_text("print('Hello')", encoding="utf-8")

    report = {"results": [], "errors": []}

    with patch(
        "app.analysis.semgrep_runner.subprocess.run"
    ) as mock_run:
        mock_run.return_value = subprocess.CompletedProcess(
            args=["semgrep"],
            returncode=0,
            stdout=json.dumps(report),
            stderr="",
        )

        findings = SemgrepRunner().scan(target)

    assert findings == []


def test_scan_converts_semgrep_issue(
    tmp_path,
    sample_semgrep_issue,
):
    target = tmp_path / "example.py"
    target.write_text("password = 'secret123'", encoding="utf-8")

    report = {
        "results": [sample_semgrep_issue],
        "errors": [],
    }

    with patch(
        "app.analysis.semgrep_runner.subprocess.run"
    ) as mock_run:
        mock_run.return_value = subprocess.CompletedProcess(
            args=["semgrep"],
            returncode=0,
            stdout=json.dumps(report),
            stderr="",
        )

        findings = SemgrepRunner().scan(target)

    assert len(findings) == 1
    assert findings[0].category == FindingCategory.SECURITY
    assert findings[0].severity == FindingSeverity.HIGH
    assert findings[0].confidence == 0.95
    assert findings[0].line_start == 15
    assert findings[0].title == (
        "python.lang.security.audit.hardcoded-password"
    )


def test_scan_rejects_missing_target(tmp_path):
    target = tmp_path / "missing.py"

    with pytest.raises(SemgrepRunnerError, match="does not exist"):
        SemgrepRunner().scan(target)


def test_scan_rejects_invalid_json(tmp_path):
    target = tmp_path / "example.py"
    target.write_text("print('Hello')", encoding="utf-8")

    with patch(
        "app.analysis.semgrep_runner.subprocess.run"
    ) as mock_run:
        mock_run.return_value = subprocess.CompletedProcess(
            args=["semgrep"],
            returncode=0,
            stdout="invalid json",
            stderr="",
        )

        with pytest.raises(SemgrepRunnerError, match="invalid JSON"):
            SemgrepRunner().scan(target)


def test_scan_rejects_empty_output(tmp_path):
    target = tmp_path / "example.py"
    target.write_text("print('Hello')", encoding="utf-8")

    with patch(
        "app.analysis.semgrep_runner.subprocess.run"
    ) as mock_run:
        mock_run.return_value = subprocess.CompletedProcess(
            args=["semgrep"],
            returncode=0,
            stdout="",
            stderr="",
        )

        with pytest.raises(SemgrepRunnerError, match="empty output"):
            SemgrepRunner().scan(target)


def test_scan_handles_timeout(tmp_path):
    target = tmp_path / "example.py"
    target.write_text("print('Hello')", encoding="utf-8")

    with patch(
        "app.analysis.semgrep_runner.subprocess.run",
        side_effect=subprocess.TimeoutExpired(
            cmd=["semgrep"],
            timeout=120,
        ),
    ):
        with pytest.raises(SemgrepRunnerError, match="timed out"):
            SemgrepRunner().scan(target)


def test_scan_handles_execution_error(tmp_path):
    target = tmp_path / "example.py"
    target.write_text("print('Hello')", encoding="utf-8")

    with patch(
        "app.analysis.semgrep_runner.subprocess.run",
        side_effect=OSError("Semgrep not found"),
    ):
        with pytest.raises(
            SemgrepRunnerError,
            match="execute Semgrep",
        ):
            SemgrepRunner().scan(target)


def test_scan_rejects_semgrep_report_errors(tmp_path):
    target = tmp_path / "example.py"
    target.write_text("print('Hello')", encoding="utf-8")

    report = {
        "results": [],
        "errors": [{"message": "Scan failed"}],
    }

    with patch(
        "app.analysis.semgrep_runner.subprocess.run"
    ) as mock_run:
        mock_run.return_value = subprocess.CompletedProcess(
            args=["semgrep"],
            returncode=2,
            stdout=json.dumps(report),
            stderr="Scan failed",
        )

        with pytest.raises(
            SemgrepRunnerError,
            match="scan errors",
        ):
            SemgrepRunner().scan(target)
