

import pytest

from app.database.models import Finding
from app.repositories.review_repository import ReviewRepository
from app.schemas.findings import (
    CodeFinding,
    CodeReviewResult,
    FindingCategory,
    FindingSeverity,
    FindingSource,
)


def create_test_finding(title: str) -> CodeFinding:
    return CodeFinding(
        title=title,
        category=FindingCategory.SECURITY,
        source=FindingSource.GEMINI,
        sources=[
            FindingSource.GEMINI,
            FindingSource.SEMGREP,
        ],
        severity=FindingSeverity.HIGH,
        confidence=0.95,
        file_path="app/database.py",
        line_start=10,
        line_end=12,
        description="User input may be passed directly into SQL.",
        evidence="Unsafe SQL construction detected.",
        recommendation="Use parameterized queries.",
        is_actionable=True,
    )


def create_test_review(db_session):
    repository = ReviewRepository()

    result = CodeReviewResult(
        findings=[
            create_test_finding("Potential SQL injection"),
            create_test_finding("Potential insecure data handling"),
            create_test_finding("Potential unsafe input processing"),
        ],
        summary="Three security issues detected.",
    )

    review = repository.save_review(
        db=db_session,
        repository="owner/integration-test",
        pull_number=101,
        pull_request_title="Integration Test PR",
        base_branch="main",
        head_branch="feature-test",
        head_sha="a" * 40,
        review_result=result,
    )

    findings = (
        db_session.query(Finding)
        .filter(Finding.review_id == review.id)
        .order_by(Finding.id.asc())
        .all()
    )

    return review, findings


def test_save_review_with_findings_in_postgresql(db_session):
    review, findings = create_test_review(db_session)

    assert review.id is not None
    assert review.repository == "owner/integration-test"
    assert review.pull_number == 101
    assert review.findings_count == 3
    assert len(findings) == 3

    for finding in findings:
        assert finding.approval_status == "pending"
        assert finding.published is False


def test_update_finding_approval_in_postgresql(db_session):
    repository = ReviewRepository()
    _, findings = create_test_review(db_session)

    updated = repository.update_finding_approval(
        db_session,
        findings[0].id,
        "approved",
    )

    assert updated is not None
    assert updated.approval_status == "approved"

    db_session.expire_all()
    stored = db_session.get(Finding, findings[0].id)

    assert stored is not None
    assert stored.approval_status == "approved"


def test_get_approved_unpublished_findings_in_postgresql(db_session):
    repository = ReviewRepository()
    review, findings = create_test_review(db_session)

    repository.update_finding_approval(
        db_session,
        findings[0].id,
        "approved",
    )
    repository.update_finding_approval(
        db_session,
        findings[1].id,
        "rejected",
    )

    approved = repository.get_approved_unpublished_findings(
        db_session,
        review.id,
    )

    assert len(approved) == 1
    assert approved[0].id == findings[0].id
    assert approved[0].approval_status == "approved"
    assert approved[0].published is False


def test_mark_findings_published_in_postgresql(db_session):
    repository = ReviewRepository()
    _, findings = create_test_review(db_session)

    repository.update_finding_approval(
        db_session,
        findings[0].id,
        "approved",
    )

    github_review_id = 456

    published_count = repository.mark_findings_published(
        db_session,
        [findings[0].id],
        github_review_id,
    )

    assert published_count == 1

    db_session.expire_all()

    published = db_session.get(Finding, findings[0].id)

    assert published is not None
    assert published.published is True
    assert published.published_at is not None
    assert published.published_at.tzinfo is not None
    assert published.github_review_id == github_review_id


def test_mark_findings_published_rejects_mixed_statuses_in_postgresql(
    db_session,
):
    repository = ReviewRepository()
    _, findings = create_test_review(db_session)

    repository.update_finding_approval(
        db_session,
        findings[0].id,
        "approved",
    )
    repository.update_finding_approval(
        db_session,
        findings[1].id,
        "rejected",
    )

    with pytest.raises(ValueError, match="Not all requested findings"):
        repository.mark_findings_published(
            db_session,
            [finding.id for finding in findings],
            github_review_id=456,
        )

    db_session.expire_all()

    for finding in findings:
        stored = db_session.get(Finding, finding.id)

        assert stored is not None
        assert stored.published is False
        assert stored.published_at is None
        assert stored.github_review_id is None
