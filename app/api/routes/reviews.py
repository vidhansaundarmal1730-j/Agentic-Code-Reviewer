import json
import logging

from celery.result import AsyncResult
from fastapi import APIRouter, Depends, HTTPException, Query
from kombu.exceptions import OperationalError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.analysis.context_builder import build_pr_context
from app.celery_app import celery_app
from app.config import get_settings
from app.database.session import get_db
from app.github.client import GitHubAPIError, GitHubClient
from app.github.repository_manager import (
    RepositoryManager,
    RepositoryManagerError,
)
from app.repositories.review_repository import ReviewRepository
from app.schemas.review import (
    FindingApprovalRequest,
    FindingApprovalResponse,
    PublishReviewResponse,
    PullRequestReviewRequest,
    PullRequestReviewResponse,
    ReviewDetailResponse,
    ReviewHistoryItem,
    ReviewHistoryResponse,
    ReviewTaskResponse,
    ReviewTaskStatusResponse,
)
from app.services.publishing_service import (
    PublishingService,
    PublishingServiceError,
)
from app.services.review_service import (
    ReviewService,
    ReviewServiceError,
)
from app.tasks.review_tasks import review_github_pull_request

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/reviews", tags=["Code Reviews"])

review_repository = ReviewRepository()


@router.post(
    "/github",
    response_model=PullRequestReviewResponse,
)
async def review_github_pull_request_sync(
    request: PullRequestReviewRequest,
    db: Session = Depends(get_db),  # noqa: B008
) -> PullRequestReviewResponse:
    """Review a GitHub pull request synchronously and save its results."""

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

            head_sha = pr_data["head"]["sha"]
            context = build_pr_context(pr_data, files)
            repository_manager = RepositoryManager()

            async with repository_manager.checkout(
                request.owner,
                request.repo,
                head_sha,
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
            head_sha=head_sha,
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

    except HTTPException:
        raise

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


@router.post(
    "/github/tasks",
    response_model=ReviewTaskResponse,
    status_code=202,
)
def submit_background_review(
    request: PullRequestReviewRequest,
) -> ReviewTaskResponse:
    """Submit a GitHub pull request review to the Celery worker."""

    settings = get_settings()

    if settings.redis_url is None:
        raise HTTPException(
            status_code=503,
            detail="Background review service is unavailable because Redis is not configured.",
        )

    try:
        task = review_github_pull_request.delay(
            request.owner,
            request.repo,
            request.pull_number,
        )

        return ReviewTaskResponse(
            task_id=task.id,
            status="PENDING",
            message="Pull request review has been queued successfully.",
        )

    except OperationalError as exc:
        logger.exception("Could not submit background review task")
        raise HTTPException(
            status_code=503,
            detail="Background review service is temporarily unavailable.",
        ) from exc

    except Exception as exc:
        logger.exception("Unexpected error while submitting background review")
        raise HTTPException(
            status_code=503,
            detail="Could not submit the background review task.",
        ) from exc


@router.get(
    "/tasks/{task_id}",
    response_model=ReviewTaskStatusResponse,
)
def get_background_review_status(
    task_id: str,
) -> ReviewTaskStatusResponse:
    """Retrieve the status and result of a background review task."""

    settings = get_settings()

    if settings.redis_url is None:
        raise HTTPException(
            status_code=503,
            detail="Background review service is unavailable because Redis is not configured.",
        )

    try:
        task_result = AsyncResult(task_id, app=celery_app)
        status = task_result.state

        result = None
        error = None

        if status == "SUCCESS":
            if isinstance(task_result.result, dict):
                result = task_result.result

        elif status == "FAILURE":
            error = "Background review failed. Check worker logs for details."

        return ReviewTaskStatusResponse(
            task_id=task_id,
            status=status,
            result=result,
            error=error,
        )

    except Exception as exc:
        logger.exception("Could not retrieve background task status")
        raise HTTPException(
            status_code=503,
            detail="Could not retrieve background task status.",
        ) from exc


@router.patch(
    "/findings/{finding_id}/approval",
    response_model=FindingApprovalResponse,
)
def update_finding_approval(
    finding_id: int,
    request: FindingApprovalRequest,
    db: Session = Depends(get_db),  # noqa: B008
) -> FindingApprovalResponse:
    """Approve or reject an individual review finding."""

    try:
        finding = review_repository.update_finding_approval(
            db=db,
            finding_id=finding_id,
            approval_status=request.approval_status,
        )

        if finding is None:
            raise HTTPException(
                status_code=404,
                detail="Finding not found.",
            )

        return FindingApprovalResponse(
            finding_id=finding.id,
            approval_status=finding.approval_status,
            published=finding.published,
            message=f"Finding {request.approval_status} successfully.",
        )

    except HTTPException:
        raise

    except ValueError as exc:
        raise HTTPException(
            status_code=409,
            detail=str(exc),
        ) from exc

    except SQLAlchemyError as exc:
        logger.exception("Failed to update finding approval")
        raise HTTPException(
            status_code=500,
            detail="Could not update finding approval.",
        ) from exc


@router.post(
    "/{review_id}/publish",
    response_model=PublishReviewResponse,
)
async def publish_approved_findings(
    review_id: int,
    db: Session = Depends(get_db),  # noqa: B008
) -> PublishReviewResponse:
    """Publish human-approved findings as GitHub PR review comments."""

    try:
        service = PublishingService()

        result = await service.publish(
            db=db,
            review_id=review_id,
        )

        return PublishReviewResponse(**result)

    except PublishingServiceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.message,
        ) from exc

    except SQLAlchemyError as exc:
        logger.exception(
            "Database error while publishing review %s",
            review_id,
        )
        raise HTTPException(
            status_code=500,
            detail="Database error occurred during publication.",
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
                    "sources": json.loads(finding.sources),
                    "severity": finding.severity,
                    "confidence": finding.confidence,
                    "file_path": finding.file_path,
                    "line_start": finding.line_start,
                    "line_end": finding.line_end,
                    "description": finding.description,
                    "evidence": finding.evidence,
                    "recommendation": finding.recommendation,
                    "is_actionable": finding.is_actionable,
                    "approval_status": finding.approval_status,
                    "published": finding.published,
                    "published_at": (
                        finding.published_at.isoformat()
                        if finding.published_at
                        else None
                    ),
                }
                for finding in review.findings
            ],
        )

    except HTTPException:
        raise

    except SQLAlchemyError as exc:
        logger.exception("Failed to retrieve review details")
        raise HTTPException(
            status_code=500,
            detail="Could not retrieve review details.",
        ) from exc