
import io
import zipfile
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

import app.github.repository_manager as repository_manager_module
from app.github.repository_manager import (
    RepositoryManager,
    RepositoryManagerError,
)


def create_zip_archive(files: dict[str, str]) -> bytes:
    """Create an in-memory ZIP archive for testing."""

    buffer = io.BytesIO()

    with zipfile.ZipFile(
        buffer,
        mode="w",
        compression=zipfile.ZIP_DEFLATED,
    ) as archive:
        for filename, content in files.items():
            archive.writestr(filename, content)

    return buffer.getvalue()


def create_mock_http_client(response):
    """Create a mocked asynchronous HTTP client."""

    client = AsyncMock()
    client.__aenter__.return_value = client
    client.__aexit__.return_value = None
    client.get.return_value = response

    return client


@pytest.fixture
def manager(monkeypatch):
    """Create RepositoryManager with a mocked GitHub token."""

    settings = MagicMock()
    settings.github_token.get_secret_value.return_value = "test-token"

    monkeypatch.setattr(
        repository_manager_module,
        "get_settings",
        lambda: settings,
    )

    return RepositoryManager()


@pytest.fixture
def mock_http(monkeypatch):
    """Patch httpx.AsyncClient."""

    def _mock(response):
        client = create_mock_http_client(response)

        monkeypatch.setattr(
            repository_manager_module.httpx,
            "AsyncClient",
            lambda **kwargs: client,
        )

        return client

    return _mock


def test_repository_manager_initialization(manager):
    assert manager.token == "test-token"


def test_repository_manager_missing_github_token(monkeypatch):
    settings = MagicMock()
    settings.github_token = None

    monkeypatch.setattr(
        repository_manager_module,
        "get_settings",
        lambda: settings,
    )

    with pytest.raises(
        ValueError,
        match="GitHub token is not configured",
    ):
        RepositoryManager()


@pytest.mark.asyncio
async def test_checkout_successfully_downloads_repository(
    manager,
    mock_http,
):
    archive_content = create_zip_archive(
        {
            "test-repo-main/main.py": "print('Hello World')",
            "test-repo-main/README.md": "# Test Repository",
        }
    )

    response = MagicMock()
    response.content = archive_content

    mock_http(response)

    async with manager.checkout(
        owner="test-owner",
        repo="test-repo",
        commit_sha="abc123",
    ) as repository_path:

        assert repository_path.exists()
        assert (repository_path / "main.py").exists()
        assert (repository_path / "README.md").exists()

        content = (repository_path / "main.py").read_text()
        assert content == "print('Hello World')"


@pytest.mark.asyncio
async def test_checkout_handles_http_status_error(
    manager,
    mock_http,
):
    response = MagicMock()

    response.status_code = 404
    response.request = httpx.Request(
        "GET",
        "https://api.github.com/test",
    )

    response.raise_for_status.side_effect = (
        httpx.HTTPStatusError(
            "Not found",
            request=response.request,
            response=response,
        )
    )

    mock_http(response)

    with pytest.raises(
        RepositoryManagerError,
        match="HTTP 404",
    ):
        async with manager.checkout(
            owner="test-owner",
            repo="test-repo",
            commit_sha="abc123",
        ):
            pass


@pytest.mark.asyncio
async def test_checkout_handles_network_error(
    manager,
    monkeypatch,
):
    client = AsyncMock()

    client.__aenter__.return_value = client
    client.__aexit__.return_value = None

    client.get.side_effect = httpx.ConnectError(
        "Connection failed"
    )

    monkeypatch.setattr(
        repository_manager_module.httpx,
        "AsyncClient",
        lambda **kwargs: client,
    )

    with pytest.raises(
        RepositoryManagerError,
        match="Could not connect to GitHub",
    ):
        async with manager.checkout(
            owner="test-owner",
            repo="test-repo",
            commit_sha="abc123",
        ):
            pass


@pytest.mark.asyncio
async def test_checkout_handles_invalid_zip(
    manager,
    mock_http,
):
    response = MagicMock()
    response.content = b"This is not a valid ZIP archive"

    mock_http(response)

    with pytest.raises(
        RepositoryManagerError,
        match="invalid repository archive",
    ):
        async with manager.checkout(
            owner="test-owner",
            repo="test-repo",
            commit_sha="abc123",
        ):
            pass


@pytest.mark.asyncio
async def test_checkout_rejects_archive_without_repository_directory(
    manager,
    mock_http,
):
    archive_content = create_zip_archive(
        {
            "README.md": "# Test Repository",
        }
    )

    response = MagicMock()
    response.content = archive_content

    mock_http(response)

    with pytest.raises(
        RepositoryManagerError,
        match="Unexpected GitHub archive structure",
    ):
        async with manager.checkout(
            owner="test-owner",
            repo="test-repo",
            commit_sha="abc123",
        ):
            pass


@pytest.mark.asyncio
async def test_checkout_rejects_multiple_repository_directories(
    manager,
    mock_http,
):
    archive_content = create_zip_archive(
        {
            "repo-one/main.py": "print('one')",
            "repo-two/main.py": "print('two')",
        }
    )

    response = MagicMock()
    response.content = archive_content

    mock_http(response)

    with pytest.raises(
        RepositoryManagerError,
        match="Unexpected GitHub archive structure",
    ):
        async with manager.checkout(
            owner="test-owner",
            repo="test-repo",
            commit_sha="abc123",
        ):
            pass


def test_extract_safely_allows_valid_archive(tmp_path):
    archive_path = tmp_path / "valid.zip"
    destination = tmp_path / "extracted"

    destination.mkdir()

    archive_content = create_zip_archive(
        {
            "repository/main.py": "print('Hello')",
            "repository/README.md": "# Repository",
        }
    )

    archive_path.write_bytes(archive_content)

    RepositoryManager._extract_safely(
        archive_path,
        destination,
    )

    assert (
        destination / "repository" / "main.py"
    ).exists()

    assert (
        destination / "repository" / "README.md"
    ).exists()


def test_extract_safely_rejects_absolute_paths(tmp_path):
    archive_path = tmp_path / "malicious.zip"
    destination = tmp_path / "extracted"

    destination.mkdir()

    archive_content = create_zip_archive(
        {
            "C:/outside.py": "print('malicious')",
        }
    )

    archive_path.write_bytes(archive_content)

    with pytest.raises(
        RepositoryManagerError,
        match="Unsafe absolute path",
    ):
        RepositoryManager._extract_safely(
            archive_path,
            destination,
        )


def test_extract_safely_rejects_path_traversal(tmp_path):
    archive_path = tmp_path / "malicious.zip"
    destination = tmp_path / "extracted"

    destination.mkdir()

    archive_content = create_zip_archive(
        {
            "../outside.py": "print('malicious')",
        }
    )

    archive_path.write_bytes(archive_content)

    with pytest.raises(
        RepositoryManagerError,
        match="Unsafe path detected",
    ):
        RepositoryManager._extract_safely(
            archive_path,
            destination,
        )
