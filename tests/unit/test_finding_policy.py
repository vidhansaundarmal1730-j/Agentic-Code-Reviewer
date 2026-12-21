import pytest

from app.analysis.finding_policy import FindingPolicy
from app.schemas.findings import (
    CodeFinding,
    FindingCategory,
    FindingSeverity,
)


@pytest.fixture
def sample_finding():
    return CodeFinding(
        title="Potential security issue",
        category=FindingCategory.SECURITY,
        severity=FindingSeverity.MEDIUM,
        confidence=0.90,
        file_path="app/main.py",
        line_start=10,
        line_end=10,
        description="Potential security issue detected.",
        evidence="example_code()",
        recommendation="Review the code.",
        is_actionable=True,
    )


def test_keeps_normal_finding(sample_finding):
    policy = FindingPolicy()

    result = policy.filter_findings([sample_finding])

    assert result == [sample_finding]


def test_filters_bandit_assert_in_test_file(sample_finding):
    policy = FindingPolicy()

    finding = sample_finding.model_copy(
        update={
            "title": "assert_used",
            "file_path": "tests/test_example.py",
        }
    )

    result = policy.filter_findings([finding])

    assert result == []


def test_keeps_bandit_assert_in_application_file(sample_finding):
    policy = FindingPolicy()

    finding = sample_finding.model_copy(
        update={
            "title": "assert_used",
            "file_path": "app/main.py",
        }
    )

    result = policy.filter_findings([finding])

    assert result == [finding]


def test_filters_low_confidence_finding(sample_finding):
    policy = FindingPolicy(minimum_confidence=0.70)

    finding = sample_finding.model_copy(
        update={"confidence": 0.40}
    )

    result = policy.filter_findings([finding])

    assert result == []


def test_keeps_finding_at_confidence_threshold(sample_finding):
    policy = FindingPolicy(minimum_confidence=0.70)

    finding = sample_finding.model_copy(
        update={"confidence": 0.70}
    )

    result = policy.filter_findings([finding])

    assert result == [finding]


def test_can_disable_test_assert_filter(sample_finding):
    policy = FindingPolicy(
        ignore_bandit_asserts_in_tests=False
    )

    finding = sample_finding.model_copy(
        update={
            "title": "assert_used",
            "file_path": "tests/test_example.py",
        }
    )

    result = policy.filter_findings([finding])

    assert result == [finding]


def test_rejects_invalid_confidence_threshold():
    with pytest.raises(ValueError):
        FindingPolicy(minimum_confidence=1.5)