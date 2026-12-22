
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.schemas.findings import (
    CodeFinding,
    CodeReviewResult,
    FindingCategory,
    FindingSeverity,
)
from app.services.review_service import (
    ReviewService,
    ReviewServiceError,
)


@pytest.fixture
def sample_finding():
    return CodeFinding(
        title="Potential null value error",
        category=FindingCategory.BUG,
        severity=FindingSeverity.MEDIUM,
        confidence=0.85,
        file_path="example.py",
        line_start=2,
        line_end=2,
        description="A null value may cause an error.",
        evidence="result = None",
        recommendation="Validate the value before using it.",
        is_actionable=True,
    )


@pytest.fixture
def review_service(sample_finding):
    bug_reviewer = MagicMock()
    bug_reviewer.review = AsyncMock(
        return_value=CodeReviewResult(
            findings=[sample_finding],
            summary="Gemini review completed.",
        )
    )

    bandit_runner = MagicMock()
    bandit_runner.scan.return_value = [sample_finding]

    semgrep_runner = MagicMock()
    semgrep_runner.scan.return_value = [sample_finding]

    return ReviewService(
        bug_reviewer=bug_reviewer,
        bandit_runner=bandit_runner,
        semgrep_runner=semgrep_runner,
    )


@pytest.mark.asyncio
async def test_review_combines_all_analysis_tools(
    tmp_path,
    review_service,
    sample_finding,
):
    target = tmp_path / "example.py"
    target.write_text(
        "def example():\n    result = None\n",
        encoding="utf-8",
    )

    pr_context = {
        "files": [
            {"filename": "example.py"}
        ]
    }

    result = await review_service.review(
        pr_context,
        tmp_path,
    )

    assert len(result.findings) == 1
    assert result.findings[0].title == sample_finding.title

    review_service.bug_reviewer.review.assert_awaited_once()
    review_service.bandit_runner.scan.assert_called_once()
    review_service.semgrep_runner.scan.assert_called_once()


@pytest.mark.asyncio
async def test_review_rejects_missing_repository(
    review_service,
    tmp_path,
):
    missing_path = tmp_path / "missing"

    with pytest.raises(
        ReviewServiceError,
        match="does not exist",
    ):
        await review_service.review(
            {"files": []},
            missing_path,
        )


@pytest.mark.asyncio
async def test_review_skips_missing_changed_file(
    tmp_path,
    review_service,
):
    pr_context = {
        "files": [
            {"filename": "missing.py"}
        ]
    }

    result = await review_service.review(
        pr_context,
        tmp_path,
    )

    assert len(result.findings) == 1
    review_service.bandit_runner.scan.assert_not_called()
    review_service.semgrep_runner.scan.assert_not_called()


@pytest.mark.asyncio
async def test_review_rejects_path_traversal(
    tmp_path,
    review_service,
):
    pr_context = {
        "files": [
            {"filename": "../outside.py"}
        ]
    }

    with pytest.raises(
        ReviewServiceError,
        match="invalid file path",
    ):
        await review_service.review(
            pr_context,
            tmp_path,
        )

def test_filter_keeps_findings_on_added_lines(sample_finding):
    finding = sample_finding.model_copy(
        update={
            "line_start": 10,
            "line_end": 12,
        }
    )

    file_data = {
        "added_lines": [
            {"line_number": 12, "content": "new_code()"}
        ]
    }

    result = ReviewService._filter_added_line_findings(
        [finding],
        file_data,
    )

    assert len(result) == 1


def test_filter_removes_findings_on_unchanged_lines(sample_finding):
    finding = sample_finding.model_copy(
        update={
            "line_start": 10,
            "line_end": 12,
        }
    )

    file_data = {
        "added_lines": [
            {"line_number": 20, "content": "new_code()"}
        ]
    }

    result = ReviewService._filter_added_line_findings(
        [finding],
        file_data,
    )

    assert result == []

@pytest.mark.asyncio
async def test_review_continues_when_gemini_is_unavailable(
    tmp_path,
    sample_finding,
):
    from app.agents.bug_reviewer import BugReviewerError

    target = tmp_path / "example.py"
    target.write_text(
        "def example():\n    result = None\n",
        encoding="utf-8",
    )

    bug_reviewer = MagicMock()
    bug_reviewer.review = AsyncMock(
        side_effect=BugReviewerError("Gemini returned HTTP 503.")
    )

    bandit_runner = MagicMock()
    bandit_runner.scan.return_value = [sample_finding]

    semgrep_runner = MagicMock()
    semgrep_runner.scan.return_value = [sample_finding]

    service = ReviewService(
        bug_reviewer=bug_reviewer,
        bandit_runner=bandit_runner,
        semgrep_runner=semgrep_runner,
    )

    pr_context = {
        "files": [
            {
                "filename": "example.py",
                "added_lines": [
                    {
                        "line_number": 2,
                        "content": "    result = None",
                    }
                ],
            }
        ]
    }

    result = await service.review(pr_context, tmp_path)

    assert len(result.findings) == 1
    assert "AI analysis unavailable" in result.summary
    assert "HTTP 503" in result.summary

    bug_reviewer.review.assert_awaited_once()
    bandit_runner.scan.assert_called_once()
    semgrep_runner.scan.assert_called_once()
