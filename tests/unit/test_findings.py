
import pytest
from pydantic import ValidationError

from app.schemas.findings import (
    CodeFinding,
    CodeReviewResult,
    FindingCategory,
    FindingSeverity,
)


@pytest.fixture
def valid_finding():
    return {
        "title": "Missing null validation",
        "category": FindingCategory.BUG,
        "severity": FindingSeverity.MEDIUM,
        "confidence": 0.92,
        "file_path": "app/example.py",
        "line_start": 10,
        "line_end": 12,
        "description": "A null value may cause an attribute error.",
        "evidence": "The object is accessed without a null check.",
        "recommendation": "Validate the object before accessing it.",
        "is_actionable": True,
    }


def test_create_valid_finding(valid_finding):
    finding = CodeFinding(**valid_finding)

    assert finding.title == "Missing null validation"
    assert finding.category == FindingCategory.BUG
    assert finding.severity == FindingSeverity.MEDIUM
    assert finding.confidence == 0.92


def test_reject_invalid_confidence(valid_finding):
    valid_finding["confidence"] = 1.5

    with pytest.raises(ValidationError):
        CodeFinding(**valid_finding)


def test_reject_invalid_line_number(valid_finding):
    valid_finding["line_start"] = 0

    with pytest.raises(ValidationError):
        CodeFinding(**valid_finding)


def test_create_review_result(valid_finding):
    finding = CodeFinding(**valid_finding)

    result = CodeReviewResult(
        findings=[finding],
        summary="One potential bug was identified.",
    )

    assert len(result.findings) == 1
    assert result.summary == "One potential bug was identified."


def test_empty_review_result():
    result = CodeReviewResult(
        summary="No issues identified."
    )

    assert result.findings == []


def test_reject_invalid_line_range(valid_finding):
    valid_finding["line_start"] = 20
    valid_finding["line_end"] = 15

    with pytest.raises(
        ValidationError,
        match="line_end cannot be smaller",
    ):
        CodeFinding(**valid_finding)
