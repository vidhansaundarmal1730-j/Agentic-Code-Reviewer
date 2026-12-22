from types import SimpleNamespace
from unittest.mock import Mock

from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.api.routes import reviews as review_routes
from app.main import app


def test_background_review_returns_503_without_redis(monkeypatch):
    """Background submission should fail clearly when Redis is not configured."""

    monkeypatch.setattr(
        review_routes,
        "get_settings",
        lambda: SimpleNamespace(redis_url=None),
    )

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/reviews/github/tasks",
            json={
                "owner": "test-owner",
                "repo": "test-repo",
                "pull_number": 1,
            },
        )

    assert response.status_code == 503
    assert "Redis is not configured" in response.json()["detail"]


def test_background_review_submission_returns_task_id(monkeypatch):
    """A successfully queued task should return its task ID."""

    monkeypatch.setattr(
        review_routes,
        "get_settings",
        lambda: SimpleNamespace(
            redis_url=SecretStr("redis://localhost:6379/0")
        ),
    )

    mock_delay = Mock(return_value=SimpleNamespace(id="test-task-123"))

    monkeypatch.setattr(
        review_routes,
        "review_github_pull_request",
        SimpleNamespace(delay=mock_delay),
    )

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/reviews/github/tasks",
            json={
                "owner": "test-owner",
                "repo": "test-repo",
                "pull_number": 1,
            },
        )

    assert response.status_code == 202
    assert response.json()["task_id"] == "test-task-123"
    assert response.json()["status"] == "PENDING"

    mock_delay.assert_called_once_with("test-owner", "test-repo", 1)


def test_background_review_status_returns_success_result(monkeypatch):
    """A completed task should return its saved review result."""

    monkeypatch.setattr(
        review_routes,
        "get_settings",
        lambda: SimpleNamespace(
            redis_url=SecretStr("redis://localhost:6379/0")
        ),
    )

    expected_result = {
        "review_id": 10,
        "repository": "test-owner/test-repo",
        "pull_number": 1,
        "findings_count": 2,
    }

    fake_result = SimpleNamespace(
        state="SUCCESS",
        result=expected_result,
    )

    monkeypatch.setattr(
        review_routes,
        "AsyncResult",
        lambda task_id, app: fake_result,
    )

    with TestClient(app) as client:
        response = client.get(
            "/api/v1/reviews/tasks/test-task-123"
        )

    assert response.status_code == 200
    assert response.json()["task_id"] == "test-task-123"
    assert response.json()["status"] == "SUCCESS"
    assert response.json()["result"] == expected_result
    assert response.json()["error"] is None


def test_background_review_status_returns_safe_failure_message(monkeypatch):
    """A failed task should not expose internal exception details."""

    monkeypatch.setattr(
        review_routes,
        "get_settings",
        lambda: SimpleNamespace(
            redis_url=SecretStr("redis://localhost:6379/0")
        ),
    )

    fake_result = SimpleNamespace(
        state="FAILURE",
        result=RuntimeError("Internal database connection details"),
    )

    monkeypatch.setattr(
        review_routes,
        "AsyncResult",
        lambda task_id, app: fake_result,
    )

    with TestClient(app) as client:
        response = client.get(
            "/api/v1/reviews/tasks/test-task-456"
        )

    assert response.status_code == 200
    assert response.json()["status"] == "FAILURE"
    assert response.json()["result"] is None
    assert response.json()["error"] == (
        "Background review failed. Check worker logs for details."
    )