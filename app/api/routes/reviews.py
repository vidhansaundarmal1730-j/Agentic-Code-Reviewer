from fastapi import APIRouter, HTTPException

from app.analysis.context_builder import build_pr_context
from app.github.client import GitHubAPIError, GitHubClient
from app.github.repository_manager import (
    RepositoryManager,
    RepositoryManagerError,
)
from app.schemas.review import (
    PullRequestReviewRequest,
    PullRequestReviewResponse,
)
from app.services.review_service import (
    ReviewService,
    ReviewServiceError,
)

router = APIRouter(prefix="/api/v1/reviews", tags=["Code Reviews"])


@router.post(
    "/github",
    response_model=PullRequestReviewResponse,
)
async def review_github_pull_request(
    request: PullRequestReviewRequest,
) -> PullRequestReviewResponse:
    """Review a GitHub pull request using AI and static analysis."""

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
                result = await service.review(
                    context,
                    repo_root,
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