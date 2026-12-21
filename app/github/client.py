
from typing import Any
from urllib.parse import quote

import httpx

from app.config import get_settings

GITHUB_API_BASE_URL = "https://api.github.com"


class GitHubAPIError(Exception):
    """Raised when the GitHub API returns an unsuccessful response."""

    def __init__(self, status_code: int, message: str) -> None:
        self.status_code = status_code
        self.message = message
        super().__init__(f"GitHub API error ({status_code}): {message}")


class GitHubClient:
    """Asynchronous client for interacting with the GitHub REST API."""

    def __init__(
        self,
        token: str | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        settings = get_settings()

        access_token = token or (
            settings.github_token.get_secret_value()
            if settings.github_token
            else None
        )

        if not access_token:
            raise ValueError("GitHub token is not configured.")

        self._owns_client = client is None

        self.client = client or httpx.AsyncClient(
            base_url=GITHUB_API_BASE_URL,
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {access_token}",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "Agentic-Code-Reviewer",
            },
            timeout=30.0,
        )

    async def close(self) -> None:
        """Close the HTTP client when this instance owns it."""
        if self._owns_client:
            await self.client.aclose()

    async def __aenter__(self) -> "GitHubClient":
        return self

    async def __aexit__(self, *args: object) -> None:
        await self.close()

    async def _request(
        self,
        method: str,
        endpoint: str,
        **kwargs: Any,
    ) -> Any:
        """Send an API request and handle GitHub API errors."""
        try:
            response = await self.client.request(
                method,
                endpoint,
                **kwargs,
            )
            response.raise_for_status()

        except httpx.HTTPStatusError as exc:
            try:
                message = exc.response.json().get(
                    "message",
                    exc.response.text,
                )
            except ValueError:
                message = exc.response.text

            raise GitHubAPIError(
                status_code=exc.response.status_code,
                message=str(message),
            ) from exc

        except httpx.RequestError as exc:
            raise GitHubAPIError(
                status_code=0,
                message="Unable to connect to GitHub API.",
            ) from exc

        if response.status_code == 204:
            return None

        try:
            return response.json()
        except ValueError as exc:
            raise GitHubAPIError(
                status_code=502,
                message="Unexpected response from GitHub API: invalid JSON.",
            ) from exc

    async def get_repository(
        self,
        owner: str,
        repo: str,
    ) -> dict[str, Any]:
        """Retrieve repository information."""
        owner = quote(owner, safe="")
        repo = quote(repo, safe="")

        return await self._request(
            "GET",
            f"/repos/{owner}/{repo}",
        )

    async def get_pull_request(
        self,
        owner: str,
        repo: str,
        pull_number: int,
    ) -> dict[str, Any]:
        """Retrieve pull request metadata."""
        owner = quote(owner, safe="")
        repo = quote(repo, safe="")

        return await self._request(
            "GET",
            f"/repos/{owner}/{repo}/pulls/{pull_number}",
        )

    async def list_pull_request_files(
        self,
        owner: str,
        repo: str,
        pull_number: int,
    ) -> list[dict[str, Any]]:
        """Retrieve all changed files from a pull request."""
        owner = quote(owner, safe="")
        repo = quote(repo, safe="")

        files: list[dict[str, Any]] = []
        page = 1
        per_page = 100

        while True:
            result = await self._request(
                "GET",
                f"/repos/{owner}/{repo}/pulls/{pull_number}/files",
                params={
                    "page": page,
                    "per_page": per_page,
                },
            )

            if not isinstance(result, list):
                raise GitHubAPIError(
                    status_code=502,
                    message="Unexpected response while retrieving PR files.",
                )

            files.extend(result)

            if len(result) < per_page:
                break

            page += 1

        return files

    async def create_pull_request_review(
        self,
        owner: str,
        repo: str,
        pull_number: int,
        commit_id: str,
        body: str,
        comments: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Publish inline comments as a GitHub pull request review."""

        owner = quote(owner, safe="")
        repo = quote(repo, safe="")

        payload = {
            "commit_id": commit_id,
            "body": body,
            "event": "COMMENT",
            "comments": comments,
        }

        result = await self._request(
            "POST",
            f"/repos/{owner}/{repo}/pulls/{pull_number}/reviews",
            json=payload,
        )

        if not isinstance(result, dict):
            raise GitHubAPIError(
                status_code=502,
                message="Unexpected response while publishing PR review.",
            )

        return result
