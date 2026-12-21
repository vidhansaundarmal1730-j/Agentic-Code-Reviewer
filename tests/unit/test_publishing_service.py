
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from app.github.client import GitHubAPIError
from app.services.publishing_service import (
    PublishingService,
    PublishingServiceError,
)


def create_review():
    """Create a sample saved review."""

    return SimpleNamespace(
        id=1,
        repository="owner/test-repo",
        pull_number=1,
        head_sha="a" * 40,
    )


def create_finding(line_start=10, line_end=12):
    """Create a sample approved finding."""

    return SimpleNamespace(
        id=101,
        title="Potential SQL injection vulnerability",
        severity="high",
        description="User input may be passed directly into SQL.",
        evidence="Unsafe SQL query construction.",
        recommendation="Use parameterized queries.",
        file_path="app/database.py",
        line_start=line_start,
        line_end=line_end,
    )


def create_github_client():
    """Create a mocked GitHub client."""

    github = MagicMock()

    github.get_pull_request = AsyncMock(
        return_value={
            "head": {
                "sha": "a" * 40,
            }
        }
    )

    github.list_pull_request_files = AsyncMock(
        return_value=[
            {
                "filename": "app/database.py",
                "status": "modified",
                "additions": 3,
                "deletions": 0,
                "patch": (
                    "@@ -8,0 +9,3 @@\n"
                    "+line 9\n"
                    "+line 10\n"
                    "+line 11"
                ),
            }
        ]
    )

    github.create_pull_request_review = AsyncMock(
        return_value={
            "id": 12345,
        }
    )

    return github


def configure_github_mock(github_class, github):
    """Configure the mocked asynchronous GitHub context manager."""

    github_class.return_value.__aenter__ = AsyncMock(
        return_value=github
    )

    github_class.return_value.__aexit__ = AsyncMock(
        return_value=None
    )


@pytest.mark.asyncio
async def test_publish_approved_findings_successfully():
    """Verify successful publication of approved findings."""

    review = create_review()
    finding = create_finding()

    repository = MagicMock()
    repository.get_review_by_id_for_update.return_value = review
    repository.get_approved_unpublished_findings.return_value = [
        finding
    ]
    repository.mark_findings_published.return_value = 1

    github = create_github_client()
    db = MagicMock()

    with patch(
        "app.services.publishing_service.GitHubClient"
    ) as github_class:
        configure_github_mock(github_class, github)

        service = PublishingService(repository=repository)

        result = await service.publish(
            db=db,
            review_id=1,
        )

    assert result["review_id"] == 1
    assert result["github_review_id"] == 12345
    assert result["published_count"] == 1

    repository.get_review_by_id_for_update.assert_called_once_with(
        db=db,
        review_id=1,
    )

    repository.mark_findings_published.assert_called_once_with(
        db=db,
        finding_ids=[finding.id],
        github_review_id=12345,
    )

    github.create_pull_request_review.assert_awaited_once()


@pytest.mark.asyncio
async def test_publish_review_not_found():
    """Return 404 when the saved review does not exist."""

    repository = MagicMock()
    repository.get_review_by_id_for_update.return_value = None

    db = MagicMock()
    service = PublishingService(repository=repository)

    with pytest.raises(PublishingServiceError) as exc_info:
        await service.publish(
            db=db,
            review_id=999,
        )

    assert exc_info.value.status_code == 404
    assert exc_info.value.message == "Review not found."

    db.rollback.assert_called_once()


@pytest.mark.asyncio
async def test_publish_review_without_commit_sha():
    """Prevent publishing a review without a recorded commit SHA."""

    review = create_review()
    review.head_sha = None

    repository = MagicMock()
    repository.get_review_by_id_for_update.return_value = review

    db = MagicMock()
    service = PublishingService(repository=repository)

    with pytest.raises(PublishingServiceError) as exc_info:
        await service.publish(
            db=db,
            review_id=1,
        )

    assert exc_info.value.status_code == 409
    assert "no recorded commit SHA" in str(exc_info.value)

    db.rollback.assert_called_once()
    repository.get_approved_unpublished_findings.assert_not_called()


@pytest.mark.asyncio
async def test_publish_without_approved_findings():
    """Prevent publication when no approved findings exist."""

    repository = MagicMock()
    repository.get_review_by_id_for_update.return_value = create_review()
    repository.get_approved_unpublished_findings.return_value = []

    db = MagicMock()
    service = PublishingService(repository=repository)

    with pytest.raises(PublishingServiceError) as exc_info:
        await service.publish(
            db=db,
            review_id=1,
        )

    assert exc_info.value.status_code == 409
    assert "no approved unpublished findings" in str(exc_info.value)

    db.rollback.assert_called_once()


@pytest.mark.asyncio
async def test_publish_commit_sha_mismatch():
    """Prevent publishing findings against a different PR commit."""

    repository = MagicMock()
    repository.get_review_by_id_for_update.return_value = create_review()
    repository.get_approved_unpublished_findings.return_value = [
        create_finding()
    ]

    github = create_github_client()

    github.get_pull_request = AsyncMock(
        return_value={
            "head": {
                "sha": "b" * 40,
            }
        }
    )

    db = MagicMock()

    with patch(
        "app.services.publishing_service.GitHubClient"
    ) as github_class:
        configure_github_mock(github_class, github)

        service = PublishingService(repository=repository)

        with pytest.raises(PublishingServiceError) as exc_info:
            await service.publish(
                db=db,
                review_id=1,
            )

    assert exc_info.value.status_code == 409
    assert "pull request has changed" in str(exc_info.value)

    github.create_pull_request_review.assert_not_awaited()
    repository.mark_findings_published.assert_not_called()
    db.rollback.assert_called_once()


@pytest.mark.asyncio
async def test_publish_finding_outside_added_lines():
    """Do not publish comments outside added PR lines."""

    repository = MagicMock()
    repository.get_review_by_id_for_update.return_value = create_review()
    repository.get_approved_unpublished_findings.return_value = [
        create_finding(
            line_start=100,
            line_end=105,
        )
    ]

    github = create_github_client()
    db = MagicMock()

    with patch(
        "app.services.publishing_service.GitHubClient"
    ) as github_class:
        configure_github_mock(github_class, github)

        service = PublishingService(repository=repository)

        with pytest.raises(PublishingServiceError) as exc_info:
            await service.publish(
                db=db,
                review_id=1,
            )

    assert exc_info.value.status_code == 422
    assert "None of the approved findings" in str(exc_info.value)

    github.create_pull_request_review.assert_not_awaited()
    repository.mark_findings_published.assert_not_called()
    db.rollback.assert_called_once()


@pytest.mark.asyncio
async def test_publish_github_api_error():
    """Verify GitHub API errors are reported safely."""

    repository = MagicMock()
    repository.get_review_by_id_for_update.return_value = create_review()
    repository.get_approved_unpublished_findings.return_value = [
        create_finding()
    ]

    github = create_github_client()

    github.create_pull_request_review = AsyncMock(
        side_effect=GitHubAPIError(
            status_code=403,
            message="GitHub permission denied.",
        )
    )

    db = MagicMock()

    with patch(
        "app.services.publishing_service.GitHubClient"
    ) as github_class:
        configure_github_mock(github_class, github)

        service = PublishingService(repository=repository)

        with pytest.raises(PublishingServiceError) as exc_info:
            await service.publish(
                db=db,
                review_id=1,
            )

    assert exc_info.value.status_code == 403
    assert "GitHub permission denied" in str(exc_info.value)
    assert "Verify GitHub before retrying" not in str(exc_info.value)

    db.rollback.assert_called_once()
    repository.mark_findings_published.assert_not_called()


@pytest.mark.asyncio
async def test_database_failure_after_github_publication():
    """Report uncertain status if database tracking fails."""

    repository = MagicMock()
    repository.get_review_by_id_for_update.return_value = create_review()
    repository.get_approved_unpublished_findings.return_value = [
        create_finding()
    ]

    repository.mark_findings_published.side_effect = RuntimeError(
        "Database connection failed."
    )

    github = create_github_client()
    db = MagicMock()

    with patch(
        "app.services.publishing_service.GitHubClient"
    ) as github_class:
        configure_github_mock(github_class, github)

        service = PublishingService(repository=repository)

        with pytest.raises(PublishingServiceError) as exc_info:
            await service.publish(
                db=db,
                review_id=1,
            )

    assert exc_info.value.status_code == 500
    assert "Verify GitHub before retrying" in str(exc_info.value)

    github.create_pull_request_review.assert_awaited_once()
    repository.mark_findings_published.assert_called_once()
    db.rollback.assert_called_once()


@pytest.mark.asyncio
async def test_publish_invalid_repository_format():
    """Reject an invalid stored repository name before contacting GitHub."""

    review = create_review()
    review.repository = "invalid-repository-format"

    repository = MagicMock()
    repository.get_review_by_id_for_update.return_value = review

    db = MagicMock()
    service = PublishingService(repository=repository)

    with patch(
        "app.services.publishing_service.GitHubClient"
    ) as github_class:
        with pytest.raises(PublishingServiceError) as exc_info:
            await service.publish(
                db=db,
                review_id=1,
            )

    assert exc_info.value.status_code == 400
    assert "owner/repository format" in str(exc_info.value)

    github_class.assert_not_called()

    repository.get_approved_unpublished_findings.assert_called_once_with(
        db=db,
        review_id=1,
    )

    db.rollback.assert_called_once()


@pytest.mark.asyncio
async def test_publish_network_failure():
    """Handle a connection failure during GitHub review publication."""

    repository = MagicMock()
    repository.get_review_by_id_for_update.return_value = create_review()
    repository.get_approved_unpublished_findings.return_value = [
        create_finding()
    ]

    github = create_github_client()

    github.create_pull_request_review = AsyncMock(
        side_effect=httpx.ConnectError(
            "Connection timed out."
        )
    )

    db = MagicMock()

    with patch(
        "app.services.publishing_service.GitHubClient"
    ) as github_class:
        configure_github_mock(github_class, github)

        service = PublishingService(repository=repository)

        with pytest.raises(PublishingServiceError) as exc_info:
            await service.publish(
                db=db,
                review_id=1,
            )

    assert exc_info.value.status_code == 500
    assert "Verify GitHub before retrying" in str(exc_info.value)

    github.create_pull_request_review.assert_awaited_once()
    repository.mark_findings_published.assert_not_called()
    db.rollback.assert_called_once()


@pytest.mark.asyncio
async def test_publish_github_server_error():
    """Warn about uncertain publication after a GitHub server error."""

    repository = MagicMock()
    repository.get_review_by_id_for_update.return_value = create_review()
    repository.get_approved_unpublished_findings.return_value = [
        create_finding()
    ]

    github = create_github_client()

    github.create_pull_request_review = AsyncMock(
        side_effect=GitHubAPIError(
            status_code=500,
            message="GitHub internal server error.",
        )
    )

    db = MagicMock()

    with patch(
        "app.services.publishing_service.GitHubClient"
    ) as github_class:
        configure_github_mock(github_class, github)

        service = PublishingService(repository=repository)

        with pytest.raises(PublishingServiceError) as exc_info:
            await service.publish(
                db=db,
                review_id=1,
            )

    assert exc_info.value.status_code == 500
    assert "Verify GitHub before retrying" in str(exc_info.value)
    assert "GitHub internal server error" in str(exc_info.value)

    github.create_pull_request_review.assert_awaited_once()
    repository.mark_findings_published.assert_not_called()
    db.rollback.assert_called_once()
