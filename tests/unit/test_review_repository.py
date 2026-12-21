
import json

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.models import Finding, Review
from app.database.session import Base
from app.repositories.review_repository import ReviewRepository
from app.schemas.findings import (
    CodeFinding,
    CodeReviewResult,
    FindingCategory,
    FindingSeverity,
    FindingSource,
)


def create_test_finding(title: str) -> CodeFinding:
    """Create a test finding."""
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
        evidence="query = 'SELECT * FROM users WHERE id=' + user_id",
        recommendation="Use parameterized queries instead.",
        is_actionable=True,
    )


def create_test_database():
    """Create an isolated in-memory SQLite database."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    Base.metadata.create_all(bind=engine)

    test_session = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
    )

    return engine, test_session()


def create_test_review(db):
    """Create a review containing three test findings."""
    repository = ReviewRepository()

    review_result = CodeReviewResult(
        findings=[
            create_test_finding("Potential SQL injection vulnerability"),
            create_test_finding("Potential insecure data handling"),
            create_test_finding("Potential unsafe input processing"),
        ],
        summary="Three security issues detected.",
    )

    review = repository.save_review(
        db=db,
        repository="owner/test-repo",
        pull_number=1,
        pull_request_title="Test pull request",
        base_branch="main",
        head_branch="feature/test",
        head_sha="a" * 40,
        review_result=review_result,
    )

    findings = (
        db.query(Finding)
        .filter(Finding.review_id == review.id)
        .order_by(Finding.id.asc())
        .all()
    )

    return review, findings


def test_save_review_with_findings():
    """Verify review persistence and default approval status."""

    engine, db = create_test_database()

    try:
        finding = create_test_finding(
            "Potential SQL injection vulnerability"
        )

        review_result = CodeReviewResult(
            findings=[finding],
            summary="One security issue detected.",
        )

        repository = ReviewRepository()
        expected_head_sha = "a" * 40

        saved_review = repository.save_review(
            db=db,
            repository="owner/test-repo",
            pull_number=1,
            pull_request_title="Test pull request",
            base_branch="main",
            head_branch="feature/test",
            head_sha=expected_head_sha,
            review_result=review_result,
        )

        stored_review = db.get(Review, saved_review.id)

        assert stored_review is not None
        assert stored_review.repository == "owner/test-repo"
        assert stored_review.pull_number == 1
        assert stored_review.findings_count == 1
        assert stored_review.head_sha == expected_head_sha

        stored_findings = (
            db.query(Finding)
            .filter(Finding.review_id == saved_review.id)
            .all()
        )

        assert len(stored_findings) == 1

        stored_finding = stored_findings[0]

        assert stored_finding.title == (
            "Potential SQL injection vulnerability"
        )
        assert stored_finding.severity == "high"

        stored_sources = json.loads(stored_finding.sources)

        assert stored_sources == ["gemini", "semgrep"]
        assert stored_finding.approval_status == "pending"
        assert stored_finding.published is False
        assert stored_finding.published_at is None
        assert stored_finding.github_review_id is None

    finally:
        db.close()
        engine.dispose()


def test_get_approved_unpublished_findings():
    """Return only approved findings that are not published."""

    engine, db = create_test_database()

    try:
        review, findings = create_test_review(db)
        repository = ReviewRepository()

        repository.update_finding_approval(
            db,
            findings[0].id,
            "approved",
        )

        repository.update_finding_approval(
            db,
            findings[1].id,
            "rejected",
        )

        approved_findings = (
            repository.get_approved_unpublished_findings(
                db,
                review.id,
            )
        )

        assert len(approved_findings) == 1
        assert approved_findings[0].id == findings[0].id
        assert approved_findings[0].approval_status == "approved"
        assert approved_findings[0].published is False

    finally:
        db.close()
        engine.dispose()


def test_mark_findings_published():
    """Record GitHub review ID for approved findings only."""

    engine, db = create_test_database()

    try:
        review, findings = create_test_review(db)
        repository = ReviewRepository()

        repository.update_finding_approval(
            db,
            findings[0].id,
            "approved",
        )

        repository.update_finding_approval(
            db,
            findings[1].id,
            "rejected",
        )

        github_review_id = 456

        published_count = repository.mark_findings_published(
            db,
             [findings[0].id],
            github_review_id=github_review_id,
        )

        assert published_count == 1

        db.expire_all()

        approved = db.get(Finding, findings[0].id)
        rejected = db.get(Finding, findings[1].id)
        pending = db.get(Finding, findings[2].id)

        assert approved is not None
        assert approved.published is True
        assert approved.published_at is not None
        assert approved.github_review_id == github_review_id

        assert rejected is not None
        assert rejected.published is False
        assert rejected.published_at is None
        assert rejected.github_review_id is None

        assert pending is not None
        assert pending.published is False
        assert pending.published_at is None
        assert pending.github_review_id is None

    finally:
        db.close()
        engine.dispose()


def test_mark_findings_published_with_empty_list():
    """Return zero when no finding IDs are provided."""

    engine, db = create_test_database()

    try:
        repository = ReviewRepository()

        result = repository.mark_findings_published(
            db,
            [],
            github_review_id=456,
        )

        assert result == 0

    finally:
        db.close()
        engine.dispose()


def test_mark_findings_published_rejects_mixed_approval_statuses():
    """Reject mixed finding IDs without partially publishing findings."""

    engine, db = create_test_database()

    try:
        review, findings = create_test_review(db)
        repository = ReviewRepository()

        repository.update_finding_approval(
            db,
            findings[0].id,
            "approved",
        )

        repository.update_finding_approval(
            db,
            findings[1].id,
            "rejected",
        )

        try:
            repository.mark_findings_published(
                db,
                [finding.id for finding in findings],
                github_review_id=456,
            )
            raise AssertionError("Expected ValueError was not raised.")

        except ValueError as exc:
            assert "Not all requested findings" in str(exc)

        db.expire_all()

        for finding in findings:
            stored_finding = db.get(Finding, finding.id)

            assert stored_finding is not None
            assert stored_finding.published is False
            assert stored_finding.published_at is None
            assert stored_finding.github_review_id is None

    finally:
        db.close()
        engine.dispose()
