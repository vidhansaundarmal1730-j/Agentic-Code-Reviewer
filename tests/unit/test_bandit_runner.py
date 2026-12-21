
import json
import subprocess
from unittest.mock import patch

import pytest

from app.analysis.bandit_runner import (
    BanditRunner,
    BanditRunnerError,
)
from app.schemas.findings import FindingCategory, FindingSeverity


@pytest.fixture
def sample_bandit_issue():
    return {
        "test_name": "hardcoded_password_string",
        "issue_severity": "HIGH",
        "issue_confidence": "HIGH",
        "filename": "app/example.py",
        "line_number": 10,
        "issue_text": "Possible hardcoded password.",
        "code": "password = 'secret123'",
        "more_info": "https://bandit.readthedocs.io/",
    }


def test_scan_returns_empty_list_when_no_issues(tmp_path):
    target = tmp_path / "example.py"
    target.write_text("print('Hello')", encoding="utf-8")

    report = {"results": []}

    with patch(
        "app.analysis.bandit_runner.subprocess.run"
    ) as mock_run:
        mock_run.return_value = subprocess.CompletedProcess(
            args=["bandit"],
            returncode=0,
            stdout=json.dumps(report),
            stderr="",
        )

        findings = BanditRunner().scan(target)

    assert findings == []


def test_scan_converts_bandit_issue(
    tmp_path,
    sample_bandit_issue,
):
    target = tmp_path / "example.py"
    target.write_text("password = 'secret123'", encoding="utf-8")

    report = {"results": [sample_bandit_issue]}

    with patch(
        "app.analysis.bandit_runner.subprocess.run"
    ) as mock_run:
        mock_run.return_value = subprocess.CompletedProcess(
            args=["bandit"],
            returncode=1,
            stdout=json.dumps(report),
            stderr="",
        )

        findings = BanditRunner().scan(target)

    assert len(findings) == 1
    assert findings[0].category == FindingCategory.SECURITY
    assert findings[0].severity == FindingSeverity.HIGH
    assert findings[0].confidence == 0.95
    assert findings[0].line_start == 10
    assert findings[0].title == "hardcoded_password_string"


def test_scan_rejects_missing_target(tmp_path):
    target = tmp_path / "missing.py"

    with pytest.raises(BanditRunnerError, match="does not exist"):
        BanditRunner().scan(target)


def test_scan_rejects_invalid_json(tmp_path):
    target = tmp_path / "example.py"
    target.write_text("print('Hello')", encoding="utf-8")

    with patch(
        "app.analysis.bandit_runner.subprocess.run"
    ) as mock_run:
        mock_run.return_value = subprocess.CompletedProcess(
            args=["bandit"],
            returncode=0,
            stdout="invalid json",
            stderr="",
        )

        with pytest.raises(BanditRunnerError, match="invalid JSON"):
            BanditRunner().scan(target)


def test_scan_rejects_empty_output(tmp_path):
    target = tmp_path / "example.py"
    target.write_text("print('Hello')", encoding="utf-8")

    with patch(
        "app.analysis.bandit_runner.subprocess.run"
    ) as mock_run:
        mock_run.return_value = subprocess.CompletedProcess(
            args=["bandit"],
            returncode=0,
            stdout="",
            stderr="",
        )

        with pytest.raises(BanditRunnerError, match="empty output"):
            BanditRunner().scan(target)


def test_scan_handles_timeout(tmp_path):
    target = tmp_path / "example.py"
    target.write_text("print('Hello')", encoding="utf-8")

    with patch(
        "app.analysis.bandit_runner.subprocess.run",
        side_effect=subprocess.TimeoutExpired(
            cmd=["bandit"],
            timeout=120,
        ),
    ):
        with pytest.raises(BanditRunnerError, match="timed out"):
            BanditRunner().scan(target)


def test_scan_handles_execution_error(tmp_path):
    target = tmp_path / "example.py"
    target.write_text("print('Hello')", encoding="utf-8")

    with patch(
        "app.analysis.bandit_runner.subprocess.run",
        side_effect=OSError("Bandit not found"),
    ):
        with pytest.raises(
            BanditRunnerError,
            match="execute Bandit",
        ):
            BanditRunner().scan(target)
