
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import SQLAlchemyError

import app.api.routes.reviews as reviews_module
from app.github.client import GitHubAPIError
from app.github.repository_manager import RepositoryManagerError
from app.schemas.review import PullRequestReviewRequest
from app.services.review_service import ReviewServiceError


@pytest.fixture
def sync_review_dependencies(monkeypatch):
    """Mock dependencies for synchronous GitHub review endpoint."""

    github = AsyncMock()
    github.__aenter__ = AsyncMock(return_value=github)
    github.__aexit__ = AsyncMock(return_value=None)

    github.get_repository.return_value = {
        "full_name": "test-owner/test-repo",
    }

    github.get_pull_request.return_value = {
        "title": "Test pull request",
        "base": {"ref": "main"},
        "head": {
            "ref": "feature",
            "sha": "abc123",
            "repo": {"full_name": "test-owner/test-repo"},
        },
    }

    github.list_pull_request_files.return_value = [
        {"filename": "app/main.py"}
    ]

    repository_root = MagicMock()

    repository_manager = MagicMock()

    @asynccontextmanager
    async def checkout(owner, repo, commit_sha):
        yield repository_root

    repository_manager.checkout = checkout

    finding = SimpleNamespace(
        model_dump=lambda mode: {
            "title": "Potential issue",
            "severity": "medium",
        }
    )

    review_result = SimpleNamespace(
        findings=[finding],
        summary="Review completed successfully.",
    )

    review_service = MagicMock()
    review_service.review = AsyncMock(return_value=review_result)

    review_repository = MagicMock()

    monkeypatch.setattr(
        reviews_module,
        "GitHubClient",
        lambda: github,
    )
    monkeypatch.setattr(
        reviews_module,
        "RepositoryManager",
        lambda: repository_manager,
    )
    monkeypatch.setattr(
        reviews_module,
        "ReviewService",
        lambda: review_service,
    )
    monkeypatch.setattr(
        reviews_module,
        "build_pr_context",
        lambda pr_data, files: "mock context",
    )
    monkeypatch.setattr(
        reviews_module,
        "review_repository",
        review_repository,
    )

    return {
        "github": github,
        "repository_manager": repository_manager,
        "repository_root": repository_root,
        "review_service": review_service,
        "review_repository": review_repository,
        "review_result": review_result,
    }


@pytest.fixture
def review_request():
    return PullRequestReviewRequest(
        owner="test-owner",
        repo="test-repo",
        pull_number=10,
    )


@pytest.mark.asyncio
async def test_sync_review_success(
    sync_review_dependencies,
    review_request,
):
    dependencies = sync_review_dependencies
    db = MagicMock()

    result = await reviews_module.review_github_pull_request_sync(
        request=review_request,
        db=db,
    )

    assert result.repository == "test-owner/test-repo"
    assert result.pull_number == 10
    assert result.pull_request_title == "Test pull request"
    assert result.base_branch == "main"
    assert result.head_branch == "feature"
    assert result.findings_count == 1
    assert result.review_summary == "Review completed successfully."

    dependencies["review_service"].review.assert_awaited_once_with(
        "mock context",
        dependencies["repository_root"],
    )

    dependencies["review_repository"].save_review.assert_called_once()

    assert (
        dependencies["review_repository"].save_review.call_args.kwargs[
            "head_sha"
        ]
        == "abc123"
    )


@pytest.mark.asyncio
async def test_sync_review_rejects_missing_head_repository(
    sync_review_dependencies,
    review_request,
):
    dependencies = sync_review_dependencies

    dependencies["github"].get_pull_request.return_value[
        "head"
    ]["repo"] = None

    with pytest.raises(HTTPException) as exc_info:
        await reviews_module.review_github_pull_request_sync(
            request=review_request,
            db=MagicMock(),
        )

    assert exc_info.value.status_code == 400
    assert (
        exc_info.value.detail
        == "Pull request head repository is unavailable."
    )


@pytest.mark.asyncio
async def test_sync_review_handles_github_error(
    sync_review_dependencies,
    review_request,
):
    github = sync_review_dependencies["github"]

    github.get_repository.side_effect = GitHubAPIError(
        status_code=403,
        message="GitHub permission denied.",
    )

    with pytest.raises(HTTPException) as exc_info:
        await reviews_module.review_github_pull_request_sync(
            request=review_request,
            db=MagicMock(),
        )

    assert exc_info.value.status_code == 403
    assert exc_info.value.detail == "GitHub permission denied."


@pytest.mark.asyncio
async def test_sync_review_uses_default_github_error_status(
    sync_review_dependencies,
    review_request,
):
    github = sync_review_dependencies["github"]

    github.get_repository.side_effect = GitHubAPIError(
        status_code=None,
        message="GitHub unavailable.",
    )

    with pytest.raises(HTTPException) as exc_info:
        await reviews_module.review_github_pull_request_sync(
            request=review_request,
            db=MagicMock(),
        )

    assert exc_info.value.status_code == 502


@pytest.mark.asyncio
async def test_sync_review_handles_repository_manager_error(
    sync_review_dependencies,
    review_request,
    monkeypatch,
):
    @asynccontextmanager
    async def failed_checkout(owner, repo, commit_sha):
        raise RepositoryManagerError("Repository download failed.")
        yield

    repository_manager = MagicMock()
    repository_manager.checkout = failed_checkout

    monkeypatch.setattr(
        reviews_module,
        "RepositoryManager",
        lambda: repository_manager,
    )

    with pytest.raises(HTTPException) as exc_info:
        await reviews_module.review_github_pull_request_sync(
            request=review_request,
            db=MagicMock(),
        )

    assert exc_info.value.status_code == 502
    assert exc_info.value.detail == "Repository download failed."


@pytest.mark.asyncio
async def test_sync_review_handles_review_service_error(
    sync_review_dependencies,
    review_request,
):
    review_service = sync_review_dependencies["review_service"]

    review_service.review.side_effect = ReviewServiceError(
        "Code analysis failed."
    )

    with pytest.raises(HTTPException) as exc_info:
        await reviews_module.review_github_pull_request_sync(
            request=review_request,
            db=MagicMock(),
        )

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Code analysis failed."


@pytest.mark.asyncio
async def test_sync_review_handles_database_error(
    sync_review_dependencies,
    review_request,
):
    repository = sync_review_dependencies["review_repository"]

    repository.save_review.side_effect = SQLAlchemyError(
        "Database unavailable."
    )

    with pytest.raises(HTTPException) as exc_info:
        await reviews_module.review_github_pull_request_sync(
            request=review_request,
            db=MagicMock(),
        )

    assert exc_info.value.status_code == 500
    assert (
        exc_info.value.detail
        == "Review completed, but saving it to the database failed."
    )
