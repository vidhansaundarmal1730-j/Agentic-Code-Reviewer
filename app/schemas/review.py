from pydantic import BaseModel, Field, field_validator


class PullRequestReviewRequest(BaseModel):
    """Request model for reviewing a GitHub pull request."""

    owner: str = Field(min_length=1, max_length=100)
    repo: str = Field(min_length=1, max_length=100)
    pull_number: int = Field(gt=0)

    @field_validator("owner", "repo")
    @classmethod
    def validate_name(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Value cannot be empty.")

        if "/" in value or "\\" in value:
            raise ValueError("Invalid GitHub owner or repository name.")

        return value


class PullRequestReviewResponse(BaseModel):
    """Response model for a GitHub pull request review."""

    repository: str
    pull_number: int
    pull_request_title: str
    base_branch: str
    head_branch: str
    findings_count: int
    review_summary: str
    findings: list[dict]