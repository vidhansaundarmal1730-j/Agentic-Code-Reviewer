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
    result = aggregator.aggregate([sample_finding, sample_finding])

    assert len(result.findings) == 1


def test_aggregate_keeps_different_titles(sample_finding):
    aggregator = FindingAggregator()

    second_finding = sample_finding.model_copy(
        update={"title": "Potential incorrect calculation"}
    )

    result = aggregator.aggregate([sample_finding, second_finding])

    assert len(result.findings) == 2


def test_aggregate_keeps_different_files(sample_finding):
    aggregator = FindingAggregator()

    second_finding = sample_finding.model_copy(
        update={"file_path": "app/other.py"}
    )

    result = aggregator.aggregate([sample_finding, second_finding])

    assert len(result.findings) == 2


def test_aggregate_keeps_non_overlapping_lines(sample_finding):
    aggregator = FindingAggregator()

    second_finding = sample_finding.model_copy(
        update={"line_start": 20, "line_end": 20}
    )

    result = aggregator.aggregate([sample_finding, second_finding])

    assert len(result.findings) == 2


def test_aggregate_merges_severity_and_confidence(sample_finding):
    aggregator = FindingAggregator()

    second_finding = sample_finding.model_copy(
        update={
            "severity": FindingSeverity.HIGH,
            "confidence": 0.95,
        }
    )

    result = aggregator.aggregate([sample_finding, second_finding])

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

    result = aggregator.aggregate([sample_finding, second_finding])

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

    result = aggregator.aggregate([sample_finding, second_finding])

    assert result.findings[0].sources == [
        FindingSource.GEMINI,
        FindingSource.SEMGREP,
    ]


def test_aggregate_merges_same_eval_vulnerability_from_three_tools():
    aggregator = FindingAggregator()

    gemini_finding = CodeFinding(
        title="Arbitrary code execution via unsafe eval()",
        category=FindingCategory.SECURITY,
        source=FindingSource.GEMINI,
        severity=FindingSeverity.CRITICAL,
        confidence=0.99,
        file_path="review_demo.py",
        line_start=3,
        line_end=3,
        description="Using eval() on user-supplied input allows arbitrary code execution.",
        evidence="return eval(expression)",
        recommendation="Avoid eval() and use a safe expression parser.",
    )

    bandit_finding = CodeFinding(
        title="blacklist",
        category=FindingCategory.SECURITY,
        source=FindingSource.BANDIT,
        severity=FindingSeverity.MEDIUM,
        confidence=0.95,
        file_path="review_demo.py",
        line_start=3,
        line_end=3,
        description="Use of possibly insecure function - consider using safer ast.literal_eval.",
        evidence='3     return eval(expression)\n',
        recommendation="Reference: Bandit B307 eval blacklist.",
    )

    semgrep_finding = CodeFinding(
        title="python.lang.security.audit.eval-detected.eval-detected",
        category=FindingCategory.SECURITY,
        source=FindingSource.SEMGREP,
        severity=FindingSeverity.MEDIUM,
        confidence=0.50,
        file_path="review_demo.py",
        line_start=3,
        line_end=3,
        description="Detected the use of eval(). This can be a code injection vulnerability.",
        evidence="return eval(expression)",
        recommendation="Review the flagged eval usage.",
    )

    result = aggregator.aggregate(
        [
            gemini_finding,
            bandit_finding,
            semgrep_finding,
        ]
    )

    assert len(result.findings) == 1

    merged = result.findings[0]

    assert merged.source == FindingSource.GEMINI
    assert set(merged.sources) == {
        FindingSource.GEMINI,
        FindingSource.BANDIT,
        FindingSource.SEMGREP,
    }
    assert merged.severity == FindingSeverity.CRITICAL
    assert merged.confidence == 0.99
    assert merged.file_path == "review_demo.py"
    assert merged.line_start == 3
    assert merged.line_end == 3
