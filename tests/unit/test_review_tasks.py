
import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.exc import SQLAlchemyError

import app.tasks.review_tasks as review_tasks_module


@pytest.fixture
def workflow_dependencies(monkeypatch):
    """Mock external dependencies used by the async review workflow."""

    # Mock GitHub client
    github = AsyncMock()
    github.__aenter__ = AsyncMock(return_value=github)
    github.__aexit__ = AsyncMock(return_value=None)

    github.get_repository.return_value = {
        "full_name": "test-owner/test-repo",
    }

    github.get_pull_request.return_value = {
        "title": "Test pull request",
        "base": {
            "ref": "main",
        },
        "head": {
            "ref": "feature",
            "sha": "abc123",
            "repo": {
                "full_name": "test-owner/test-repo",
            },
        },
    }

    github.list_pull_request_files.return_value = [
        {
            "filename": "app/main.py",
            "status": "modified",
        }
    ]

    # Mock repository manager
    repository_manager = MagicMock()
    repository_root = MagicMock()

    @asynccontextmanager
    async def checkout(owner, repo, commit_sha):
        yield repository_root

    repository_manager.checkout = checkout

    # Mock review result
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

    # Mock review service
    review_service = MagicMock()
    review_service.review = AsyncMock(
        return_value=review_result
    )

    # Mock database
    db = MagicMock()

    # Mock saved review
    saved_review = SimpleNamespace(id=123)

    review_repository = MagicMock()
    review_repository.save_review.return_value = saved_review

    # Mock context builder
    context = "Mock pull request context"

    import app.analysis.context_builder as context_builder_module

    monkeypatch.setattr(
        context_builder_module,
        "build_pr_context",
        lambda pr_data, files: context,
    )

    # Replace external dependency constructors
    monkeypatch.setattr(
        review_tasks_module,
        "GitHubClient",
        lambda: github,
    )

    monkeypatch.setattr(
        review_tasks_module,
        "RepositoryManager",
        lambda: repository_manager,
    )

    monkeypatch.setattr(
        review_tasks_module,
        "ReviewService",
        lambda: review_service,
    )

    monkeypatch.setattr(
        review_tasks_module,
        "ReviewRepository",
        lambda: review_repository,
    )

    monkeypatch.setattr(
        review_tasks_module,
        "SessionLocal",
        lambda: db,
    )

    return {
        "github": github,
        "repository_manager": repository_manager,
        "repository_root": repository_root,
        "review_service": review_service,
        "review_repository": review_repository,
        "review_result": review_result,
        "saved_review": saved_review,
        "db": db,
        "context": context,
    }


@pytest.mark.asyncio
async def test_run_review_successfully(
    workflow_dependencies,
):
    dependencies = workflow_dependencies

    result = await review_tasks_module._run_review(
        owner="test-owner",
        repo="test-repo",
        pull_number=10,
    )

    assert result["review_id"] == 123
    assert result["repository"] == "test-owner/test-repo"
    assert result["pull_number"] == 10
    assert result["pull_request_title"] == "Test pull request"
    assert result["findings_count"] == 1
    assert result["review_summary"] == (
        "Review completed successfully."
    )
    assert result["findings"] == [
        {
            "title": "Potential issue",
            "severity": "medium",
        }
    ]

    dependencies["github"].get_repository.assert_awaited_once_with(
        "test-owner",
        "test-repo",
    )

    dependencies["github"].get_pull_request.assert_awaited_once_with(
        "test-owner",
        "test-repo",
        10,
    )

    dependencies[
        "github"
    ].list_pull_request_files.assert_awaited_once_with(
        "test-owner",
        "test-repo",
        10,
    )

    dependencies["review_service"].review.assert_awaited_once_with(
        dependencies["context"],
        dependencies["repository_root"],
    )

    dependencies[
        "review_repository"
    ].save_review.assert_called_once()

    dependencies["db"].close.assert_called_once()


@pytest.mark.asyncio
async def test_run_review_rejects_missing_head_repository(
    workflow_dependencies,
):
    dependencies = workflow_dependencies

    dependencies["github"].get_pull_request.return_value[
        "head"
    ]["repo"] = None

    with pytest.raises(
        ValueError,
        match="Pull request head repository is unavailable",
    ):
        await review_tasks_module._run_review(
            owner="test-owner",
            repo="test-repo",
            pull_number=10,
        )

    dependencies["review_service"].review.assert_not_awaited()

    dependencies[
        "review_repository"
    ].save_review.assert_not_called()

    dependencies["db"].close.assert_not_called()


@pytest.mark.asyncio
async def test_run_review_closes_database_when_save_fails(
    workflow_dependencies,
):
    dependencies = workflow_dependencies

    dependencies[
        "review_repository"
    ].save_review.side_effect = SQLAlchemyError(
        "Database write failed"
    )

    with pytest.raises(SQLAlchemyError):
        await review_tasks_module._run_review(
            owner="test-owner",
            repo="test-repo",
            pull_number=10,
        )

    dependencies["db"].close.assert_called_once()


@pytest.mark.asyncio
async def test_run_review_propagates_github_failure(
    workflow_dependencies,
):
    dependencies = workflow_dependencies

    dependencies[
        "github"
    ].get_repository.side_effect = RuntimeError(
        "GitHub API unavailable"
    )

    with pytest.raises(
        RuntimeError,
        match="GitHub API unavailable",
    ):
        await review_tasks_module._run_review(
            owner="test-owner",
            repo="test-repo",
            pull_number=10,
        )

    dependencies["review_service"].review.assert_not_awaited()

    dependencies[
        "review_repository"
    ].save_review.assert_not_called()


def test_celery_task_returns_successful_review_result(
    monkeypatch,
):
    expected_result = {
        "review_id": 123,
        "repository": "test-owner/test-repo",
        "pull_number": 10,
        "findings_count": 1,
    }

    run_review = AsyncMock(return_value=expected_result)

    monkeypatch.setattr(
        review_tasks_module,
        "_run_review",
        run_review,
    )

    result = review_tasks_module.review_github_pull_request.run(
        owner="test-owner",
        repo="test-repo",
        pull_number=10,
    )

    assert result == expected_result

    run_review.assert_awaited_once_with(
        owner="test-owner",
        repo="test-repo",
        pull_number=10,
    )


def test_celery_task_propagates_review_failure(
    monkeypatch,
):
    run_review = AsyncMock(
        side_effect=RuntimeError("Review execution failed")
    )

    monkeypatch.setattr(
        review_tasks_module,
        "_run_review",
        run_review,
    )

    with pytest.raises(
        RuntimeError,
        match="Review execution failed",
    ):
        review_tasks_module.review_github_pull_request.run(
            owner="test-owner",
            repo="test-repo",
            pull_number=10,
        )

    run_review.assert_awaited_once_with(
        owner="test-owner",
        repo="test-repo",
        pull_number=10,
    )
