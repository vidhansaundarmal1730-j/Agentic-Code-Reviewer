
import pytest

from app.analysis.finding_aggregator import FindingAggregator
from app.schemas.findings import (
    CodeFinding,
    FindingCategory,
    FindingSeverity,
    FindingSource,
)


@pytest.fixture
def sample_finding():
    return CodeFinding(
        title="Potential null value error",
        category=FindingCategory.BUG,
        source=FindingSource.GEMINI,
        severity=FindingSeverity.MEDIUM,
        confidence=0.80,
        file_path="app/example.py",
        line_start=10,
        line_end=10,
        description="A null value may cause an error.",
        evidence="result = None",
        recommendation="Check the value before using it.",
        is_actionable=True,
    )


def test_aggregate_returns_findings(sample_finding):
    aggregator = FindingAggregator()

    result = aggregator.aggregate([sample_finding])

    assert len(result.findings) == 1
    assert result.findings[0].title == sample_finding.title


def test_aggregate_empty_findings():
    aggregator = FindingAggregator()

    result = aggregator.aggregate([])

    assert result.findings == []
    assert "0 findings" in result.summary


def test_aggregate_removes_exact_duplicates(sample_finding):
    aggregator = FindingAggregator()

    result = aggregator.aggregate([
        sample_finding,
        sample_finding,
    ])

    assert len(result.findings) == 1


def test_aggregate_keeps_different_titles(sample_finding):
    aggregator = FindingAggregator()

    second_finding = sample_finding.model_copy(
        update={"title": "Potential incorrect calculation"}
    )

    result = aggregator.aggregate([
        sample_finding,
        second_finding,
    ])

    assert len(result.findings) == 2


def test_aggregate_keeps_different_files(sample_finding):
    aggregator = FindingAggregator()

    second_finding = sample_finding.model_copy(
        update={"file_path": "app/other.py"}
    )

    result = aggregator.aggregate([
        sample_finding,
        second_finding,
    ])

    assert len(result.findings) == 2


def test_aggregate_keeps_non_overlapping_lines(sample_finding):
    aggregator = FindingAggregator()

    second_finding = sample_finding.model_copy(
        update={
            "line_start": 20,
            "line_end": 20,
        }
    )

    result = aggregator.aggregate([
        sample_finding,
        second_finding,
    ])

    assert len(result.findings) == 2


def test_aggregate_merges_severity_and_confidence(sample_finding):
    aggregator = FindingAggregator()

    second_finding = sample_finding.model_copy(
        update={
            "severity": FindingSeverity.HIGH,
            "confidence": 0.95,
        }
    )

    result = aggregator.aggregate([
        sample_finding,
        second_finding,
    ])

    assert len(result.findings) == 1
    assert result.findings[0].severity == FindingSeverity.HIGH
    assert result.findings[0].confidence == 0.95


def test_aggregate_normalizes_windows_paths(sample_finding):
    aggregator = FindingAggregator()

    finding = sample_finding.model_copy(
        update={"file_path": r"app\example.py"}
    )

    result = aggregator.aggregate([finding])

    assert result.findings[0].file_path == "app/example.py"


def test_aggregate_preserves_single_source(sample_finding):
    aggregator = FindingAggregator()

    result = aggregator.aggregate([sample_finding])

    assert result.findings[0].source == FindingSource.GEMINI
    assert result.findings[0].sources == [FindingSource.GEMINI]


def test_aggregate_merges_multiple_sources(sample_finding):
    aggregator = FindingAggregator()

    second_finding = sample_finding.model_copy(
        update={
            "source": FindingSource.SEMGREP,
            "sources": [FindingSource.SEMGREP],
        }
    )

    result = aggregator.aggregate([
        sample_finding,
        second_finding,
    ])

    assert len(result.findings) == 1
    assert set(result.findings[0].sources) == {
        FindingSource.GEMINI,
        FindingSource.SEMGREP,
    }


def test_aggregate_removes_duplicate_sources(sample_finding):
    aggregator = FindingAggregator()

    second_finding = sample_finding.model_copy(
        update={
            "sources": [
                FindingSource.GEMINI,
                FindingSource.SEMGREP,
            ]
        }
    )

    result = aggregator.aggregate([
        sample_finding,
        second_finding,
    ])

    assert result.findings[0].sources == [
        FindingSource.GEMINI,
        FindingSource.SEMGREP,
    ]
