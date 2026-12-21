
import asyncio
import json

import httpx
import pytest

from app.github.client import GitHubAPIError, GitHubClient


def create_mock_client(
    handler: httpx.MockTransport,
) -> httpx.AsyncClient:
    """Create an HTTPX client using a mocked transport."""
    return httpx.AsyncClient(
        transport=handler,
        base_url="https://api.github.com",
    )


def test_github_authentication_headers() -> None:
    """Verify that the client configures GitHub authentication headers."""
    github = GitHubClient(token="test-token")

    try:
        assert github.client.headers["Authorization"] == "Bearer test-token"
        assert github.client.headers["Accept"] == "application/vnd.github+json"
        assert github.client.headers["User-Agent"] == "Agentic-Code-Reviewer"
    finally:
        asyncio.run(github.close())


@pytest.mark.asyncio
async def test_get_repository() -> None:
    """Test successful repository retrieval."""

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.path == "/repos/octocat/Hello-World"

        return httpx.Response(
            200,
            json={
                "id": 123,
                "name": "Hello-World",
                "full_name": "octocat/Hello-World",
            },
        )

    client = create_mock_client(httpx.MockTransport(handler))
    github = GitHubClient(token="test-token", client=client)

    try:
        result = await github.get_repository("octocat", "Hello-World")

        assert result["id"] == 123
        assert result["name"] == "Hello-World"
        assert result["full_name"] == "octocat/Hello-World"
    finally:
        await github.close()
        await client.aclose()


@pytest.mark.asyncio
async def test_get_pull_request() -> None:
    """Test successful pull request retrieval."""

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.path == "/repos/octocat/Hello-World/pulls/1"

        return httpx.Response(
            200,
            json={
                "number": 1,
                "title": "Add new feature",
                "state": "open",
            },
        )

    client = create_mock_client(httpx.MockTransport(handler))
    github = GitHubClient(token="test-token", client=client)

    try:
        result = await github.get_pull_request("octocat", "Hello-World", 1)

        assert result["number"] == 1
        assert result["title"] == "Add new feature"
        assert result["state"] == "open"
    finally:
        await github.close()
        await client.aclose()


@pytest.mark.asyncio
async def test_list_pull_request_files() -> None:
    """Test retrieval of changed pull request files."""

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/repos/octocat/Hello-World/pulls/1/files"

        return httpx.Response(
            200,
            json=[
                {
                    "filename": "app/main.py",
                    "status": "modified",
                    "additions": 5,
                    "deletions": 2,
                },
                {
                    "filename": "tests/test_main.py",
                    "status": "added",
                    "additions": 10,
                    "deletions": 0,
                },
            ],
        )

    client = create_mock_client(httpx.MockTransport(handler))
    github = GitHubClient(token="test-token", client=client)

    try:
        result = await github.list_pull_request_files(
            "octocat",
            "Hello-World",
            1,
        )

        assert len(result) == 2
        assert result[0]["filename"] == "app/main.py"
        assert result[1]["status"] == "added"
    finally:
        await github.close()
        await client.aclose()


@pytest.mark.asyncio
@pytest.mark.parametrize("status_code", [401, 403, 404])
async def test_github_api_errors(status_code: int) -> None:
    """Test handling of unsuccessful GitHub API responses."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status_code,
            json={"message": "GitHub API test error"},
        )

    client = create_mock_client(httpx.MockTransport(handler))
    github = GitHubClient(token="test-token", client=client)

    try:
        with pytest.raises(GitHubAPIError) as exc_info:
            await github.get_repository("octocat", "Hello-World")

        assert exc_info.value.status_code == status_code
        assert "GitHub API test error" in exc_info.value.message
    finally:
        await github.close()
        await client.aclose()


@pytest.mark.asyncio
async def test_network_connection_error() -> None:
    """Test handling of network connection failures."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(
            "Connection failed",
            request=request,
        )

    client = create_mock_client(httpx.MockTransport(handler))
    github = GitHubClient(token="test-token", client=client)

    try:
        with pytest.raises(GitHubAPIError) as exc_info:
            await github.get_repository("octocat", "Hello-World")

        assert exc_info.value.status_code == 0
        assert "Unable to connect" in exc_info.value.message
    finally:
        await github.close()
        await client.aclose()


@pytest.mark.asyncio
async def test_pull_request_files_pagination() -> None:
    """Test that changed files are retrieved across multiple pages."""
    requested_pages: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        page = int(request.url.params["page"])
        requested_pages.append(page)

        if page == 1:
            return httpx.Response(
                200,
                json=[
                    {"filename": f"file_{i}.py"}
                    for i in range(100)
                ],
            )

        return httpx.Response(
            200,
            json=[{"filename": "file_100.py"}],
        )

    client = create_mock_client(httpx.MockTransport(handler))
    github = GitHubClient(token="test-token", client=client)

    try:
        result = await github.list_pull_request_files(
            "octocat",
            "Hello-World",
            1,
        )

        assert len(result) == 101
        assert requested_pages == [1, 2]
        assert result[-1]["filename"] == "file_100.py"
    finally:
        await github.close()
        await client.aclose()


@pytest.mark.asyncio
async def test_create_pull_request_review() -> None:
    """Test successful creation of a GitHub pull request review."""
    expected_commit = "a" * 40
    expected_comments = [
        {
            "path": "app/main.py",
            "line": 15,
            "side": "RIGHT",
            "body": "Potential bug: validate the input before processing.",
        },
        {
            "path": "app/utils.py",
            "line": 28,
            "side": "RIGHT",
            "start_line": 25,
            "start_side": "RIGHT",
            "body": "Potential security issue: validate this range.",
        },
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.url.path == (
            "/repos/octocat/Hello-World/pulls/1/reviews"
        )

        data = json.loads(request.read())

        assert data["commit_id"] == expected_commit
        assert data["event"] == "COMMENT"
        assert data["body"] == "AI-assisted code review."
        assert data["comments"] == expected_comments

        return httpx.Response(
            200,
            json={
                "id": 456,
                "state": "COMMENTED",
                "commit_id": expected_commit,
            },
        )

    client = create_mock_client(httpx.MockTransport(handler))
    github = GitHubClient(token="test-token", client=client)

    try:
        result = await github.create_pull_request_review(
            owner="octocat",
            repo="Hello-World",
            pull_number=1,
            commit_id=expected_commit,
            body="AI-assisted code review.",
            comments=expected_comments,
        )

        assert result["id"] == 456
        assert result["state"] == "COMMENTED"
        assert result["commit_id"] == expected_commit
    finally:
        await github.close()
        await client.aclose()


@pytest.mark.asyncio
async def test_create_pull_request_review_unexpected_response() -> None:
    """Test handling of an unexpected review creation response."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=["unexpected", "response"],
        )

    client = create_mock_client(httpx.MockTransport(handler))
    github = GitHubClient(token="test-token", client=client)

    try:
        with pytest.raises(GitHubAPIError) as exc_info:
            await github.create_pull_request_review(
                owner="octocat",
                repo="Hello-World",
                pull_number=1,
                commit_id="a" * 40,
                body="Test review.",
                comments=[],
            )

        assert exc_info.value.status_code == 502
        assert "Unexpected response" in exc_info.value.message
    finally:
        await github.close()
        await client.aclose()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "response_content",
    [b"", b"not-valid-json"],
)
async def test_invalid_github_json_response(
    response_content: bytes,
) -> None:
    """Test handling of empty or malformed JSON responses."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=response_content,
        )

    client = create_mock_client(httpx.MockTransport(handler))
    github = GitHubClient(token="test-token", client=client)

    try:
        with pytest.raises(GitHubAPIError) as exc_info:
            await github.get_repository("octocat", "Hello-World")

        assert exc_info.value.status_code == 502
        assert "invalid JSON" in exc_info.value.message
    finally:
        await github.close()
        await client.aclose()


@pytest.mark.asyncio
async def test_list_pull_request_files_unexpected_response() -> None:
    """Test handling of an unexpected response while retrieving PR files."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"message": "Unexpected object"},
        )

    client = create_mock_client(httpx.MockTransport(handler))
    github = GitHubClient(token="test-token", client=client)

    try:
        with pytest.raises(GitHubAPIError) as exc_info:
            await github.list_pull_request_files(
                "octocat",
                "Hello-World",
                1,
            )

        assert exc_info.value.status_code == 502
        assert "Unexpected response" in exc_info.value.message
    finally:
        await github.close()
        await client.aclose()
