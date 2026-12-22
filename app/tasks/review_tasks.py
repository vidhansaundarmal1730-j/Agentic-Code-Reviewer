import asyncio
import logging

from sqlalchemy.exc import SQLAlchemyError

from app.celery_app import celery_app
from app.database.session import SessionLocal
from app.github.client import GitHubClient
from app.github.repository_manager import RepositoryManager
from app.repositories.review_repository import ReviewRepository
from app.services.review_service import ReviewService

logger = logging.getLogger(__name__)


async def _run_review(
    owner: str,
    repo: str,
    pull_number: int,
) -> dict:
    """Fetch, analyse and save a GitHub pull request review."""

    repository_manager = RepositoryManager()

    async with GitHubClient() as github:
        repository = await github.get_repository(owner, repo)

        pr_data = await github.get_pull_request(
            owner,
            repo,
            pull_number,
        )

        files = await github.list_pull_request_files(
            owner,
            repo,
            pull_number,
        )

        if pr_data["head"]["repo"] is None:
            raise ValueError("Pull request head repository is unavailable.")

        head_sha = pr_data["head"]["sha"]

        from app.analysis.context_builder import build_pr_context

        context = build_pr_context(pr_data, files)

        async with repository_manager.checkout(
            owner,
            repo,
            head_sha,
        ) as repo_root:
            service = ReviewService()
            result = await service.review(context, repo_root)

    db = SessionLocal()

    try:
        review_repository = ReviewRepository()

        saved_review = review_repository.save_review(
            db=db,
            repository=repository["full_name"],
            pull_number=pull_number,
            pull_request_title=pr_data["title"],
            base_branch=pr_data["base"]["ref"],
            head_branch=pr_data["head"]["ref"],
            head_sha=head_sha,
            review_result=result,
        )

        return {
            "review_id": saved_review.id,
            "repository": repository["full_name"],
            "pull_number": pull_number,
            "pull_request_title": pr_data["title"],
            "findings_count": len(result.findings),
            "review_summary": result.summary,
            "findings": [
                finding.model_dump(mode="json")
                for finding in result.findings
            ],
        }

    except SQLAlchemyError:
        logger.exception("Failed to save background pull request review")
        raise

    finally:
        db.close()


@celery_app.task(
    bind=True,
    name="app.tasks.review_tasks.review_github_pull_request",
)
def review_github_pull_request(
    self,
    owner: str,
    repo: str,
    pull_number: int,
) -> dict:
    """Execute a GitHub pull request review in a Celery worker."""

    logger.info(
        "Starting background review for %s/%s PR #%s",
        owner,
        repo,
        pull_number,
    )

    try:
        result = asyncio.run(
            _run_review(
                owner=owner,
                repo=repo,
                pull_number=pull_number,
            )
        )

        logger.info(
            "Background review completed for %s/%s PR #%s",
            owner,
            repo,
            pull_number,
        )

        return result

    except Exception:
        logger.exception(
            "Background review failed for %s/%s PR #%s",
            owner,
            repo,
            pull_number,
        )
        raise