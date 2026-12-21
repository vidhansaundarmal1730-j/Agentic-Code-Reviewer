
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


def test_save_review_with_findings():
    """Verify that a review and its findings are saved correctly."""

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    Base.metadata.create_all(bind=engine)

    TestSession = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
    )

    db = TestSession()

    try:
        finding = CodeFinding(
            title="Potential SQL injection vulnerability",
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
            description=(
                "User input may be passed directly into SQL."
            ),
            evidence="query = 'SELECT * FROM users WHERE id=' + user_id",
            recommendation=(
                "Use parameterized queries instead."
            ),
            is_actionable=True,
        )

        review_result = CodeReviewResult(
            findings=[finding],
            summary="One security issue detected.",
        )

        repository = ReviewRepository()

        saved_review = repository.save_review(
            db=db,
            repository="owner/test-repo",
            pull_number=1,
            pull_request_title="Test pull request",
            base_branch="main",
            head_branch="feature/test",
            review_result=review_result,
        )

        stored_review = db.get(Review, saved_review.id)

        assert stored_review is not None
        assert stored_review.repository == "owner/test-repo"
        assert stored_review.pull_number == 1
        assert stored_review.findings_count == 1

        stored_findings = (
            db.query(Finding)
            .filter(Finding.review_id == saved_review.id)
            .all()
        )

        assert len(stored_findings) == 1
        assert stored_findings[0].title == (
            "Potential SQL injection vulnerability"
        )
        assert stored_findings[0].severity == "high"

        stored_sources = json.loads(stored_findings[0].sources)

        assert stored_sources == ["gemini", "semgrep"]

    finally:
        db.close()
        engine.dispose()
