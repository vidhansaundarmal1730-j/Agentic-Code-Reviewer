
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.routes import reviews as reviews_routes
from app.database.models import Finding, Review
from app.database.session import Base, get_db
from app.main import app


@pytest.fixture
def client():
    """Create a test client with an isolated SQLite database."""

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    Base.metadata.create_all(bind=engine)

    TestSession = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
    )

    def override_get_db():
        db = TestSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    engine.dispose()


def create_test_finding(db, published=False):
    """Create a sample review and finding for approval tests."""

    review = Review(
        repository="owner/test-repo",
        pull_number=1,
        pull_request_title="Test PR",
        base_branch="main",
        head_branch="feature-test",
        head_sha="a" * 40,
        findings_count=1,
        review_summary="One issue detected.",
    )

    db.add(review)
    db.flush()

    finding = Finding(
        review_id=review.id,
        title="Potential SQL injection vulnerability",
        category="security",
        source="gemini",
        sources='["gemini"]',
        severity="high",
        confidence=0.95,
        file_path="app/database.py",
        line_start=10,
        line_end=12,
        description="User input may be passed directly into SQL.",
        evidence="Unsafe SQL query construction.",
        recommendation="Use parameterized queries.",
        is_actionable=True,
        approval_status="pending",
        published=published,
    )

    db.add(finding)
    db.commit()
    db.refresh(finding)

    return finding.id


def test_review_history_returns_empty_list(client):
    """Verify empty review history response."""

    response = client.get("/api/v1/reviews")

    assert response.status_code == 200
    assert response.json()["total"] == 0
    assert response.json()["reviews"] == []


def test_review_history_pagination(client):
    """Verify review history pagination."""

    db_override = app.dependency_overrides[get_db]
    db = next(db_override())

    try:
        reviews = [
            Review(
                repository="owner/test-repo",
                pull_number=number,
                pull_request_title=f"Test PR {number}",
                base_branch="main",
                head_branch=f"feature-{number}",
                findings_count=0,
                review_summary=f"Review summary {number}",
            )
            for number in range(1, 4)
        ]

        db.add_all(reviews)
        db.commit()
    finally:
        db.close()

    response = client.get(
        "/api/v1/reviews?page=1&page_size=2"
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 3
    assert data["page"] == 1
    assert data["page_size"] == 2
    assert len(data["reviews"]) == 2


def test_get_review_details(client):
    """Verify retrieval of an existing review."""

    db_override = app.dependency_overrides[get_db]
    db = next(db_override())

    try:
        review = Review(
            repository="owner/test-repo",
            pull_number=1,
            pull_request_title="Test PR",
            base_branch="main",
            head_branch="feature-test",
            findings_count=0,
            review_summary="No issues found.",
        )

        db.add(review)
        db.commit()
        db.refresh(review)

        review_id = review.id
    finally:
        db.close()

    response = client.get(f"/api/v1/reviews/{review_id}")

    assert response.status_code == 200

    data = response.json()

    assert data["id"] == review_id
    assert data["repository"] == "owner/test-repo"
    assert data["pull_number"] == 1
    assert data["findings"] == []


def test_get_nonexistent_review_returns_404(client):
    """Verify 404 response for an unknown review ID."""

    response = client.get("/api/v1/reviews/9999")

    assert response.status_code == 404
    assert response.json()["detail"] == "Review not found."


def test_approve_finding(client):
    """Verify that a finding can be approved."""

    db_override = app.dependency_overrides[get_db]
    db = next(db_override())

    try:
        finding_id = create_test_finding(db)
    finally:
        db.close()

    response = client.patch(
        f"/api/v1/reviews/findings/{finding_id}/approval",
        json={"approval_status": "approved"},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["finding_id"] == finding_id
    assert data["approval_status"] == "approved"
    assert data["published"] is False
    assert data["message"] == "Finding approved successfully."


def test_reject_finding(client):
    """Verify that a finding can be rejected."""

    db_override = app.dependency_overrides[get_db]
    db = next(db_override())

    try:
        finding_id = create_test_finding(db)
    finally:
        db.close()

    response = client.patch(
        f"/api/v1/reviews/findings/{finding_id}/approval",
        json={"approval_status": "rejected"},
    )

    assert response.status_code == 200
    assert response.json()["approval_status"] == "rejected"


def test_approve_nonexistent_finding_returns_404(client):
    """Verify 404 response for an unknown finding ID."""

    response = client.patch(
        "/api/v1/reviews/findings/9999/approval",
        json={"approval_status": "approved"},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Finding not found."


def test_published_finding_cannot_change_approval(client):
    """Verify published findings cannot have approval changed."""

    db_override = app.dependency_overrides[get_db]
    db = next(db_override())

    try:
        finding_id = create_test_finding(
            db,
            published=True,
        )
    finally:
        db.close()

    response = client.patch(
        f"/api/v1/reviews/findings/{finding_id}/approval",
        json={"approval_status": "rejected"},
    )

    assert response.status_code == 409
    assert "Published findings" in response.json()["detail"]


def test_publish_approved_findings_successfully(client, monkeypatch):
    """Verify successful publishing API response."""

    class FakePublishingService:
        async def publish(self, db, review_id):
            return {
                "review_id": review_id,
                "github_review_id": 12345,
                "published_count": 2,
                "message": "GitHub review published successfully.",
            }

    monkeypatch.setattr(
        reviews_routes,
        "PublishingService",
        FakePublishingService,
    )

    response = client.post("/api/v1/reviews/1/publish")

    assert response.status_code == 200

    data = response.json()

    assert data["review_id"] == 1
    assert data["github_review_id"] == 12345
    assert data["published_count"] == 2
    assert data["message"] == "GitHub review published successfully."


def test_publish_review_not_found(client, monkeypatch):
    """Verify 404 response when the review does not exist."""

    class FakePublishingService:
        async def publish(self, db, review_id):
            raise reviews_routes.PublishingServiceError(
                "Review not found.",
                status_code=404,
            )

    monkeypatch.setattr(
        reviews_routes,
        "PublishingService",
        FakePublishingService,
    )

    response = client.post("/api/v1/reviews/9999/publish")

    assert response.status_code == 404
    assert response.json()["detail"] == "Review not found."


def test_publish_without_approved_findings(client, monkeypatch):
    """Verify 409 response when no findings are approved."""

    class FakePublishingService:
        async def publish(self, db, review_id):
            raise reviews_routes.PublishingServiceError(
                "No approved unpublished findings found.",
                status_code=409,
            )

    monkeypatch.setattr(
        reviews_routes,
        "PublishingService",
        FakePublishingService,
    )

    response = client.post("/api/v1/reviews/1/publish")

    assert response.status_code == 409
    assert "No approved unpublished findings" in response.json()["detail"]


def test_publish_database_error_returns_500(client, monkeypatch):
    """Verify 500 response when a database error occurs."""

    class FakePublishingService:
        async def publish(self, db, review_id):
            raise SQLAlchemyError("Database connection failed.")

    monkeypatch.setattr(
        reviews_routes,
        "PublishingService",
        FakePublishingService,
    )

    response = client.post("/api/v1/reviews/1/publish")

    assert response.status_code == 500
    assert response.json()["detail"] == (
        "Database error occurred during publication."
    )

def test_get_review_details_returns_sources_as_list(client):
    """Verify finding sources are returned as a JSON list."""

    db_override = app.dependency_overrides[get_db]
    db = next(db_override())

    try:
        finding_id = create_test_finding(db)
        finding = db.get(Finding, finding_id)
        review_id = finding.review_id
    finally:
        db.close()

    response = client.get(f"/api/v1/reviews/{review_id}")

    assert response.status_code == 200

    findings = response.json()["findings"]

    assert len(findings) == 1
    assert findings[0]["sources"] == ["gemini"]
    assert isinstance(findings[0]["sources"], list)
