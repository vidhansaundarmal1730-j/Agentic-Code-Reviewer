
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException
from kombu.exceptions import OperationalError
from sqlalchemy.exc import SQLAlchemyError

import app.api.routes.reviews as reviews_module
from app.schemas.review import FindingApprovalRequest


@pytest.mark.asyncio
async def test_background_review_handles_broker_error(monkeypatch):
    monkeypatch.setattr(
        reviews_module,
        "get_settings",
        lambda: SimpleNamespace(redis_url="redis://localhost:6379/0"),
    )

    monkeypatch.setattr(
        reviews_module.review_github_pull_request,
        "delay",
        MagicMock(side_effect=OperationalError("Broker unavailable")),
    )

    with pytest.raises(HTTPException) as exc_info:
        await reviews_module.submit_background_review(
            SimpleNamespace(
                owner="test-owner",
                repo="test-repo",
                pull_number=10,
            )
        )

    assert exc_info.value.status_code == 503
    assert exc_info.value.detail == (
        "Background review service is temporarily unavailable."
    )


@pytest.mark.asyncio
async def test_background_review_handles_unexpected_submission_error(
    monkeypatch,
):
    monkeypatch.setattr(
        reviews_module,
        "get_settings",
        lambda: SimpleNamespace(redis_url="redis://localhost:6379/0"),
    )

    monkeypatch.setattr(
        reviews_module.review_github_pull_request,
        "delay",
        MagicMock(side_effect=RuntimeError("Unexpected failure")),
    )

    with pytest.raises(HTTPException) as exc_info:
        await reviews_module.submit_background_review(
            SimpleNamespace(
                owner="test-owner",
                repo="test-repo",
                pull_number=10,
            )
        )

    assert exc_info.value.status_code == 503
    assert exc_info.value.detail == (
        "Could not submit the background review task."
    )


@pytest.mark.asyncio
async def test_background_status_handles_unexpected_error(monkeypatch):
    monkeypatch.setattr(
        reviews_module,
        "get_settings",
        lambda: SimpleNamespace(redis_url="redis://localhost:6379/0"),
    )

    monkeypatch.setattr(
        reviews_module,
        "AsyncResult",
        MagicMock(side_effect=RuntimeError("Redis unavailable")),
    )

    with pytest.raises(HTTPException) as exc_info:
        await reviews_module.get_background_review_status("task-123")

    assert exc_info.value.status_code == 503
    assert exc_info.value.detail == (
        "Could not retrieve background task status."
    )


@pytest.mark.asyncio
async def test_update_finding_approval_handles_database_error(monkeypatch):
    repository = MagicMock()

    repository.update_finding_approval.side_effect = SQLAlchemyError(
        "Database unavailable"
    )

    monkeypatch.setattr(
        reviews_module,
        "review_repository",
        repository,
    )

    request = FindingApprovalRequest(
        approval_status="approved"
    )

    with pytest.raises(HTTPException) as exc_info:
        await reviews_module.update_finding_approval(
            finding_id=1,
            request=request,
            db=MagicMock(),
        )

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == (
        "Could not update finding approval."
    )


@pytest.mark.asyncio
async def test_review_history_handles_database_error(monkeypatch):
    repository = MagicMock()

    repository.get_review_history.side_effect = SQLAlchemyError(
        "Database unavailable"
    )

    monkeypatch.setattr(
        reviews_module,
        "review_repository",
        repository,
    )

    with pytest.raises(HTTPException) as exc_info:
        await reviews_module.get_review_history(
            page=1,
            page_size=10,
            db=MagicMock(),
        )

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == (
        "Could not retrieve review history."
    )


@pytest.mark.asyncio
async def test_review_details_handles_database_error(monkeypatch):
    repository = MagicMock()

    repository.get_review_by_id.side_effect = SQLAlchemyError(
        "Database unavailable"
    )

    monkeypatch.setattr(
        reviews_module,
        "review_repository",
        repository,
    )

    with pytest.raises(HTTPException) as exc_info:
        await reviews_module.get_review_details(
            review_id=1,
            db=MagicMock(),
        )

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == (
        "Could not retrieve review details."
    )
