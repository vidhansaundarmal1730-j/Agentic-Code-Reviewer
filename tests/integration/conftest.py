
from collections.abc import Generator
from pathlib import Path

import pytest
from dotenv import dotenv_values
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.database.session import Base

TEST_ENV_FILE = Path(__file__).parent / ".env.test"
EXPECTED_DATABASE_NAME = "agentic_code_reviewer_test"


@pytest.fixture(scope="session")
def test_engine():
    """Create an isolated PostgreSQL engine for integration tests."""

    if not TEST_ENV_FILE.is_file():
        pytest.fail(
            f"Integration test environment file not found: {TEST_ENV_FILE}"
        )

    values = dotenv_values(TEST_ENV_FILE)
    database_url = values.get("DATABASE_URL")

    if not database_url:
        pytest.fail("DATABASE_URL is missing from tests/integration/.env.test")

    url = make_url(database_url)

    if url.database != EXPECTED_DATABASE_NAME:
        pytest.fail(
            "Integration tests can only run against "
            f"'{EXPECTED_DATABASE_NAME}'."
        )

    if url.get_backend_name() != "postgresql":
        pytest.fail("Integration tests require PostgreSQL.")

    engine = create_engine(
        url,
        pool_pre_ping=True,
    )

    yield engine

    engine.dispose()


@pytest.fixture(scope="session")
def create_test_tables(test_engine):
    """Create and remove tables in the dedicated test database."""

    Base.metadata.create_all(bind=test_engine)

    yield

    Base.metadata.drop_all(bind=test_engine)


@pytest.fixture
def db_session(
    test_engine,
    create_test_tables,
) -> Generator[Session, None, None]:
    """Provide an isolated PostgreSQL session for each test."""

    connection = test_engine.connect()
    outer_transaction = connection.begin()

    TestSession = sessionmaker(
        bind=connection,
        autoflush=False,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )

    session = TestSession()

    try:
        yield session
    finally:
        session.close()

        if outer_transaction.is_active:
            outer_transaction.rollback()

        connection.close()


@pytest.fixture
def independent_session_factory(
    test_engine,
    create_test_tables,
):
    """Create independent PostgreSQL sessions for concurrency tests."""

    return sessionmaker(
        bind=test_engine,
        autoflush=False,
        expire_on_commit=False,
    )