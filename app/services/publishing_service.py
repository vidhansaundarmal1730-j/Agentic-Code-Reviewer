
import logging

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.analysis.context_builder import build_file_context
from app.github.client import GitHubAPIError, GitHubClient
from app.repositories.review_repository import ReviewRepository

logger = logging.getLogger(__name__)


class PublishingServiceError(Exception):
    """Raised when approved findings cannot be published."""

    def __init__(self, message: str, status_code: int = 500) -> None:
        self.message = message
        self.status_code = status_code
        super().__init__(message)


class PublishingService:
    """Publish approved code findings as GitHub PR review comments."""

    def __init__(
        self,
        repository: ReviewRepository | None = None,
    ) -> None:
        self.repository = repository or ReviewRepository()

    @staticmethod
    def _parse_repository(repository: str) -> tuple[str, str]:
        """Extract GitHub owner and repository name."""

        parts = repository.split("/")

        if len(parts) != 2 or not all(parts):
            raise PublishingServiceError(
                "Stored repository name must have owner/repository format.",
                status_code=400,
            )

        return parts[0], parts[1]

    @staticmethod
    def _build_added_lines_map(
        files: list[dict],
    ) -> dict[str, set[int]]:
        """Build a mapping of file paths to their added line numbers."""

        added_lines_map: dict[str, set[int]] = {}

        for file_data in files:
            file_context = build_file_context(file_data)

            added_lines_map[file_context["filename"]] = {
                line["line_number"]
                for line in file_context["added_lines"]
            }

        return added_lines_map

    @staticmethod
    def _build_comment_body(finding) -> str:
        """Format a finding as a GitHub inline review comment."""

        return (
            f"**{finding.title}**\n\n"
            f"**Severity:** {finding.severity}\n\n"
            f"**Description:**\n{finding.description}\n\n"
            f"**Evidence:**\n```text\n{finding.evidence}\n```\n\n"
            f"**Recommendation:**\n{finding.recommendation}"
        )

    @classmethod
    def _build_comments(
        cls,
        findings: list,
        added_lines_map: dict[str, set[int]],
    ) -> tuple[list[dict], list[int]]:
        """Build comments only for findings on added PR lines."""

        comments: list[dict] = []
        comment_finding_ids: list[int] = []

        for finding in findings:
            added_lines = added_lines_map.get(
                finding.file_path,
                set(),
            )

            matching_lines = [
                line
                for line in added_lines
                if finding.line_start <= line <= finding.line_end
            ]

            if not matching_lines:
                logger.warning(
                    "Skipping finding %s because no added PR line "
                    "matches its location: %s:%s-%s",
                    finding.id,
                    finding.file_path,
                    finding.line_start,
                    finding.line_end,
                )
                continue

            comment_line = max(matching_lines)

            comments.append(
                {
                    "path": finding.file_path,
                    "line": comment_line,
                    "side": "RIGHT",
                    "body": cls._build_comment_body(finding),
                }
            )

            comment_finding_ids.append(finding.id)

        return comments, comment_finding_ids

    async def publish(
        self,
        db: Session,
        review_id: int,
    ) -> dict:
        """Publish approved findings while holding a database row lock."""

        github_publication_attempted = False

        try:
            review = self.repository.get_review_by_id_for_update(
                db=db,
                review_id=review_id,
            )

            if review is None:
                raise PublishingServiceError(
                    "Review not found.",
                    status_code=404,
                )

            if not review.head_sha:
                raise PublishingServiceError(
                    "This review has no recorded commit SHA. "
                    "Run a new review before publishing.",
                    status_code=409,
                )

            findings = self.repository.get_approved_unpublished_findings(
                db=db,
                review_id=review_id,
            )

            if not findings:
                raise PublishingServiceError(
                    "There are no approved unpublished findings to publish.",
                    status_code=409,
                )

            owner, repo = self._parse_repository(review.repository)

            async with GitHubClient() as github:
                pr_data = await github.get_pull_request(
                    owner,
                    repo,
                    review.pull_number,
                )

                current_head_sha = pr_data["head"]["sha"]

                if current_head_sha != review.head_sha:
                    raise PublishingServiceError(
                        "The pull request has changed since this review. "
                        "Run a new review before publishing findings.",
                        status_code=409,
                    )

                files = await github.list_pull_request_files(
                    owner,
                    repo,
                    review.pull_number,
                )

                added_lines_map = self._build_added_lines_map(files)

                comments, finding_ids = self._build_comments(
                    findings,
                    added_lines_map,
                )

                if not comments:
                    raise PublishingServiceError(
                        "None of the approved findings match added lines "
                        "in the current pull request diff. "
                        "No GitHub review was created.",
                        status_code=422,
                    )

                review_body = (
                    "AI-assisted code review.\n\n"
                    f"Publishing {len(comments)} "
                    "human-approved finding(s)."
                )

                # The request may reach GitHub even if the client
                # subsequently encounters a network failure.
                github_publication_attempted = True

                github_result = await github.create_pull_request_review(
                    owner=owner,
                    repo=repo,
                    pull_number=review.pull_number,
                    commit_id=review.head_sha,
                    body=review_body,
                    comments=comments,
                )

            github_review_id = github_result.get("id")

            if type(github_review_id) is not int:
                raise PublishingServiceError(
                    "GitHub may have accepted the review but returned "
                    "no valid review ID. Verify GitHub before retrying.",
                    status_code=502,
                )

            try:
                published_count = self.repository.mark_findings_published(
                    db=db,
                    finding_ids=finding_ids,
                    github_review_id=github_review_id,
                )

                if published_count != len(finding_ids):
                    raise ValueError(
                        "Not all submitted findings could be marked published."
                    )

            except (SQLAlchemyError, ValueError) as exc:
                raise PublishingServiceError(
                    "GitHub may already have accepted the review, but "
                    "the database could not record its publication. "
                    "Verify GitHub before retrying.",
                    status_code=500,
                ) from exc

            return {
                "review_id": review_id,
                "github_review_id": github_review_id,
                "published_count": published_count,
                "message": (
                    f"Successfully published {published_count} "
                    "approved finding(s) to GitHub."
                ),
            }

        except PublishingServiceError:
            db.rollback()
            raise

        except GitHubAPIError as exc:
            db.rollback()

            logger.exception(
                "GitHub API error while publishing review %s.",
                review_id,
            )

            status_code = exc.status_code or 502

            if not 400 <= status_code <= 599:
                status_code = 502

            if github_publication_attempted and status_code >= 500:
                message = (
                    "GitHub publication may have succeeded despite the "
                    "server error. Verify GitHub before retrying. "
                    f"GitHub error: {exc.message}"
                )
            else:
                message = f"GitHub API request failed: {exc.message}"

            raise PublishingServiceError(
                message,
                status_code=status_code,
            ) from exc

        except Exception as exc:
            db.rollback()

            logger.exception(
                "Publication failed for database review %s.",
                review_id,
            )

            if github_publication_attempted:
                message = (
                    "GitHub may already have accepted the review. "
                    "Verify GitHub before retrying."
                )
            else:
                message = "Publication failed before GitHub review creation."

            raise PublishingServiceError(
                message,
                status_code=500,
            ) from exc
