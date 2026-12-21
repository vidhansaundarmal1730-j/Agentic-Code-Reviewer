
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.models import Review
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


@pytest.fixture
def saved_reviews():
    """Create sample review records for API tests."""

    return [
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
