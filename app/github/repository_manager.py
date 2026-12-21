import tempfile
import zipfile
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import quote

import httpx

from app.config import get_settings

GITHUB_API_BASE_URL = "https://api.github.com"


class RepositoryManagerError(Exception):
    """Raised when repository checkout fails."""


class RepositoryManager:
    """Download GitHub repository snapshots into temporary directories."""

    def __init__(self):
        settings = get_settings()

        if not settings.github_token:
            raise ValueError("GitHub token is not configured.")

        self.token = settings.github_token.get_secret_value()

    @asynccontextmanager
    async def checkout(
        self,
        owner: str,
        repo: str,
        commit_sha: str,
    ):
        """Download and safely extract a specific repository commit."""

        owner = quote(owner, safe="")
        repo = quote(repo, safe="")
        commit_sha = quote(commit_sha, safe="")

        url = (
            f"{GITHUB_API_BASE_URL}/repos/"
            f"{owner}/{repo}/zipball/{commit_sha}"
        )

        headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {self.token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "Agentic-Code-Reviewer",
        }

        try:
            async with httpx.AsyncClient(
                timeout=60.0,
                follow_redirects=True,
            ) as client:
                response = await client.get(
                    url,
                    headers=headers,
                )
                response.raise_for_status()

            with tempfile.TemporaryDirectory(
                prefix="agentic-review-"
            ) as temporary_directory:
                workspace = Path(temporary_directory)
                archive_path = workspace / "repository.zip"
                extract_path = workspace / "source"

                archive_path.write_bytes(response.content)
                extract_path.mkdir()

                self._extract_safely(
                    archive_path,
                    extract_path,
                )

                repository_directories = [
                    path
                    for path in extract_path.iterdir()
                    if path.is_dir()
                ]

                if len(repository_directories) != 1:
                    raise RepositoryManagerError(
                        "Unexpected GitHub archive structure."
                    )

                yield repository_directories[0]

        except httpx.HTTPStatusError as exc:
            raise RepositoryManagerError(
                f"GitHub archive download failed: "
                f"HTTP {exc.response.status_code}"
            ) from exc

        except httpx.RequestError as exc:
            raise RepositoryManagerError(
                "Could not connect to GitHub to download the repository."
            ) from exc

        except zipfile.BadZipFile as exc:
            raise RepositoryManagerError(
                "GitHub returned an invalid repository archive."
            ) from exc

    @staticmethod
    def _extract_safely(
        archive_path: Path,
        destination: Path,
    ) -> None:
        """Extract ZIP contents without allowing path traversal."""

        destination = destination.resolve()

        with zipfile.ZipFile(archive_path) as archive:
            for member in archive.infolist():
                member_path = Path(member.filename)

                if member_path.is_absolute():
                    raise RepositoryManagerError(
                        "Unsafe absolute path in repository archive."
                    )

                target = (destination / member_path).resolve()

                if not target.is_relative_to(destination):
                    raise RepositoryManagerError(
                        "Unsafe path detected in repository archive."
                    )

            archive.extractall(destination)