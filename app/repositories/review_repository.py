
import json

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import Finding, Review
from app.schemas.findings import CodeReviewResult


class ReviewRepository:
    """Handle database operations for code reviews."""

    def save_review(
        self,
        db: Session,
        repository: str,
        pull_number: int,
        pull_request_title: str,
        base_branch: str,
        head_branch: str,
        review_result: CodeReviewResult,
    ) -> Review:
        """Save a review and its findings in one transaction."""

        review = Review(
            repository=repository,
            pull_number=pull_number,
            pull_request_title=pull_request_title,
            base_branch=base_branch,
            head_branch=head_branch,
            findings_count=len(review_result.findings),
            review_summary=review_result.summary,
        )

        try:
            db.add(review)
            db.flush()

            for item in review_result.findings:
                finding = Finding(
                    review_id=review.id,
                    title=item.title,
                    category=item.category.value,
                    source=item.source.value,
                    sources=json.dumps(
                        [source.value for source in item.sources]
                    ),
                    severity=item.severity.value,
                    confidence=item.confidence,
                    file_path=item.file_path,
                    line_start=item.line_start,
                    line_end=item.line_end,
                    description=item.description,
                    evidence=item.evidence,
                    recommendation=item.recommendation,
                    is_actionable=item.is_actionable,
                )

                db.add(finding)

            db.commit()
            db.refresh(review)

            return review

        except Exception:
            db.rollback()
            raise

    @staticmethod
    def get_review_history(
        db: Session,
        page: int = 1,
        page_size: int = 10,
    ) -> tuple[list[Review], int]:
        """Return paginated review history and total count."""

        total = db.scalar(
            select(func.count()).select_from(Review)
        ) or 0

        statement = (
            select(Review)
            .order_by(Review.created_at.desc(), Review.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )

        reviews = list(db.scalars(statement).all())

        return reviews, total

    @staticmethod
    def get_review_by_id(
        db: Session,
        review_id: int,
    ) -> Review | None:
        """Return one review with its associated findings."""

        statement = select(Review).where(
            Review.id == review_id
        )

        return db.scalars(statement).unique().one_or_none()
