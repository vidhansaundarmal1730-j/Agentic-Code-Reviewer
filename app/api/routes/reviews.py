
import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.analysis.context_builder import build_pr_context
from app.database.session import get_db
from app.github.client import GitHubAPIError, GitHubClient
from app.github.repository_manager import (
    RepositoryManager,
    RepositoryManagerError,
)
from app.repositories.review_repository import ReviewRepository
from app.schemas.review import (
    PullRequestReviewRequest,
    PullRequestReviewResponse,
    ReviewDetailResponse,
    ReviewHistoryItem,
    ReviewHistoryResponse,
)
from app.services.review_service import (
    ReviewService,
    ReviewServiceError,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/reviews", tags=["Code Reviews"])

review_repository = ReviewRepository()


@router.post(
    "/github",
    response_model=PullRequestReviewResponse,
)
async def review_github_pull_request(
    request: PullRequestReviewRequest,
    db: Session = Depends(get_db),  # noqa: B008
) -> PullRequestReviewResponse:
    """Review a GitHub pull request and save its results."""

    try:
        async with GitHubClient() as github:
            repository = await github.get_repository(
                request.owner,
                request.repo,
            )

            pr_data = await github.get_pull_request(
                request.owner,
                request.repo,
                request.pull_number,
            )

            files = await github.list_pull_request_files(
                request.owner,
                request.repo,
                request.pull_number,
            )

            if pr_data["head"]["repo"] is None:
                raise HTTPException(
                    status_code=400,
                    detail="Pull request head repository is unavailable.",
                )

            context = build_pr_context(pr_data, files)

            repository_manager = RepositoryManager()

            async with repository_manager.checkout(
                request.owner,
                request.repo,
                pr_data["head"]["sha"],
            ) as repo_root:
                service = ReviewService()
                result = await service.review(context, repo_root)

        review_repository.save_review(
            db=db,
            repository=repository["full_name"],
            pull_number=request.pull_number,
            pull_request_title=pr_data["title"],
            base_branch=pr_data["base"]["ref"],
            head_branch=pr_data["head"]["ref"],
            review_result=result,
        )

        return PullRequestReviewResponse(
            repository=repository["full_name"],
            pull_number=request.pull_number,
            pull_request_title=pr_data["title"],
            base_branch=pr_data["base"]["ref"],
            head_branch=pr_data["head"]["ref"],
            findings_count=len(result.findings),
            review_summary=result.summary,
            findings=[
                finding.model_dump(mode="json")
                for finding in result.findings
            ],
        )

    except GitHubAPIError as exc:
        raise HTTPException(
            status_code=exc.status_code or 502,
            detail=exc.message,
        ) from exc

    except RepositoryManagerError as exc:
        raise HTTPException(
            status_code=502,
            detail=str(exc),
        ) from exc

    except ReviewServiceError as exc:
        raise HTTPException(
            status_code=500,
            detail=str(exc),
        ) from exc

    except SQLAlchemyError as exc:
        logger.exception("Failed to save pull request review")
        raise HTTPException(
            status_code=500,
            detail="Review completed, but saving it to the database failed.",
        ) from exc


@router.get(
    "",
    response_model=ReviewHistoryResponse,
)
def get_review_history(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100),
    db: Session = Depends(get_db),  # noqa: B008
) -> ReviewHistoryResponse:
    """Get paginated review history."""

    try:
        reviews, total = review_repository.get_review_history(
            db=db,
            page=page,
            page_size=page_size,
        )

        return ReviewHistoryResponse(
            total=total,
            page=page,
            page_size=page_size,
            reviews=[
                ReviewHistoryItem(
                    id=review.id,
                    repository=review.repository,
                    pull_number=review.pull_number,
                    pull_request_title=review.pull_request_title,
                    base_branch=review.base_branch,
                    head_branch=review.head_branch,
                    findings_count=review.findings_count,
                    review_summary=review.review_summary,
                    created_at=review.created_at.isoformat(),
                )
                for review in reviews
            ],
        )

    except SQLAlchemyError as exc:
        logger.exception("Failed to retrieve review history")
        raise HTTPException(
            status_code=500,
            detail="Could not retrieve review history.",
        ) from exc


@router.get(
    "/{review_id}",
    response_model=ReviewDetailResponse,
)
def get_review_details(
    review_id: int,
    db: Session = Depends(get_db),  # noqa: B008
) -> ReviewDetailResponse:
    """Get one saved review with all its findings."""

    try:
        review = review_repository.get_review_by_id(
            db=db,
            review_id=review_id,
        )

        if review is None:
            raise HTTPException(
                status_code=404,
                detail="Review not found.",
            )

        return ReviewDetailResponse(
            id=review.id,
            repository=review.repository,
            pull_number=review.pull_number,
            pull_request_title=review.pull_request_title,
            base_branch=review.base_branch,
            head_branch=review.head_branch,
            findings_count=review.findings_count,
            review_summary=review.review_summary,
            created_at=review.created_at.isoformat(),
            findings=[
                {
                    "id": finding.id,
                    "title": finding.title,
                    "category": finding.category,
                    "source": finding.source,
                    "sources": finding.sources,
                    "severity": finding.severity,
                    "confidence": finding.confidence,
                    "file_path": finding.file_path,
                    "line_start": finding.line_start,
                    "line_end": finding.line_end,
                    "description": finding.description,
                    "evidence": finding.evidence,
                    "recommendation": finding.recommendation,
                    "is_actionable": finding.is_actionable,
                }
                for finding in review.findings
            ],
        )

    except SQLAlchemyError as exc:
        logger.exception("Failed to retrieve review details")
        raise HTTPException(
            status_code=500,
            detail="Could not retrieve review details.",
        ) from exc
