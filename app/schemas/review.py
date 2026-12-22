
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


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


class FindingApprovalRequest(BaseModel):
    """Request model for approving or rejecting a finding."""

    approval_status: Literal["approved", "rejected"]


class FindingApprovalResponse(BaseModel):
    """Response model after updating finding approval."""

    finding_id: int
    approval_status: Literal["pending", "approved", "rejected"]
    published: bool
    message: str


class PublishReviewResponse(BaseModel):
    """Response model after publishing approved findings to GitHub."""

    review_id: int
    github_review_id: int
    published_count: int
    message: str


class ReviewHistoryItem(BaseModel):
    """Response model for one review in history."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    repository: str
    pull_number: int
    pull_request_title: str
    base_branch: str
    head_branch: str
    findings_count: int
    review_summary: str
    created_at: str


class ReviewHistoryResponse(BaseModel):
    """Response model for paginated review history."""

    total: int
    page: int
    page_size: int
    reviews: list[ReviewHistoryItem]


class ReviewDetailResponse(ReviewHistoryItem):
    """Response model for one review with its findings."""

    findings: list[dict]


class ReviewTaskResponse(BaseModel):
    """Response after submitting a background review task."""

    task_id: str
    status: str
    message: str


class ReviewTaskStatusResponse(BaseModel):
    """Response containing the current background task status."""

    task_id: str
    status: str
    result: dict | None = None
    error: str | None = None