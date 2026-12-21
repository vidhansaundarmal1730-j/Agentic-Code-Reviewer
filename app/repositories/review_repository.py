
import json
from datetime import UTC, datetime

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
        head_sha: str,
        review_result: CodeReviewResult,
    ) -> Review:
        """Save a review and its findings in one transaction."""

        review = Review(
            repository=repository,
            pull_number=pull_number,
            pull_request_title=pull_request_title,
            base_branch=base_branch,
            head_branch=head_branch,
            head_sha=head_sha,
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
                    approval_status="pending",
                    published=False,
                )

                db.add(finding)

            db.commit()
            db.refresh(review)

            return review

        except Exception:
            db.rollback()
            raise

    @staticmethod
    def update_finding_approval(
        db: Session,
        finding_id: int,
        approval_status: str,
    ) -> Finding | None:
        """Update approval status while locking the parent review."""

        try:
            finding = db.get(Finding, finding_id)

            if finding is None:
                return None

            # Acquire the same parent-review lock used by publication.
            review_statement = (
                select(Review)
                .where(Review.id == finding.review_id)
                .with_for_update()
            )

            review = db.scalars(review_statement).one_or_none()

            if review is None:
                return None

            # Reload the finding after acquiring the parent lock.
            finding_statement = (
                select(Finding)
                .where(Finding.id == finding_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            finding = db.scalars(finding_statement).one_or_none()

            if finding is None:
                return None

            if finding.published:
                raise ValueError(
                    "Published findings cannot have their approval changed."
                )

            finding.approval_status = approval_status

            db.commit()
            db.refresh(finding)

            return finding

        except Exception:
            db.rollback()
            raise

    @staticmethod
    def get_approved_unpublished_findings(
        db: Session,
        review_id: int,
    ) -> list[Finding]:
        """Retrieve approved findings that have not been published."""

        statement = (
            select(Finding)
            .where(
                Finding.review_id == review_id,
                Finding.approval_status == "approved",
                Finding.published.is_(False),
            )
            .order_by(Finding.id.asc())
        )

        return list(db.scalars(statement).all())

    @staticmethod
    def mark_findings_published(
        db: Session,
        finding_ids: list[int],
        github_review_id: int,
    ) -> int:
        """Atomically mark all eligible findings as published."""

        if not finding_ids:
            return 0

        try:
            unique_finding_ids = set(finding_ids)

            statement = (
                select(Finding)
                .where(
                    Finding.id.in_(unique_finding_ids),
                    Finding.approval_status == "approved",
                    Finding.published.is_(False),
                )
                .with_for_update()
            )

            findings = list(db.scalars(statement).all())

            # Do not commit a partial publication record.
            if len(findings) != len(unique_finding_ids):
                raise ValueError(
                    "Not all requested findings are approved and unpublished."
                )

            published_at = datetime.now(UTC)

            for finding in findings:
                finding.published = True
                finding.published_at = published_at
                finding.github_review_id = github_review_id

            db.commit()

            return len(findings)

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

    @staticmethod
    def get_review_by_id_for_update(
        db: Session,
        review_id: int,
    ) -> Review | None:
        """Lock a review row to prevent concurrent publication."""

        statement = (
            select(Review)
            .where(Review.id == review_id)
            .with_for_update()
        )

        return db.scalars(statement).unique().one_or_none()
