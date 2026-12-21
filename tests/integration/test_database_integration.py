
from sqlalchemy import select

from app.database.models import Finding, Review


def test_review_and_finding_persist_in_postgresql(db_session):
    """Verify review and finding persistence using PostgreSQL."""

    review = Review(
        repository="owner/integration-test",
        pull_number=101,
        pull_request_title="Integration Test PR",
        base_branch="main",
        head_branch="feature-test",
        head_sha="a" * 40,
        findings_count=1,
        review_summary="One issue detected.",
    )

    db_session.add(review)
    db_session.flush()

    finding = Finding(
        review_id=review.id,
        title="Potential SQL injection",
        category="security",
        source="gemini",
        sources='["gemini"]',
        severity="high",
        confidence=0.95,
        file_path="app/database.py",
        line_start=10,
        line_end=12,
        description="Unsafe SQL construction detected.",
        evidence="User input is directly inserted into SQL.",
        recommendation="Use parameterized queries.",
        is_actionable=True,
        approval_status="pending",
        published=False,
    )

    db_session.add(finding)
    db_session.commit()

    review_id = review.id
    finding_id = finding.id

    saved_review = db_session.scalar(
        select(Review).where(Review.id == review_id)
    )

    saved_finding = db_session.scalar(
        select(Finding).where(Finding.id == finding_id)
    )

    assert saved_review is not None
    assert saved_review.repository == "owner/integration-test"
    assert saved_review.pull_number == 101

    assert saved_finding is not None
    assert saved_finding.title == "Potential SQL injection"
    assert saved_finding.approval_status == "pending"
    assert saved_finding.published is False
