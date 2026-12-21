
from enum import StrEnum

from pydantic import BaseModel, Field, model_validator


class FindingCategory(StrEnum):
    BUG = "bug"
    SECURITY = "security"
    PERFORMANCE = "performance"
    CODE_QUALITY = "code_quality"


class FindingSeverity(StrEnum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class FindingSource(StrEnum):
    GEMINI = "gemini"
    BANDIT = "bandit"
    SEMGREP = "semgrep"
    UNKNOWN = "unknown"


class CodeFinding(BaseModel):
    title: str = Field(min_length=5, max_length=200)
    category: FindingCategory
    source: FindingSource = FindingSource.UNKNOWN
    sources: list[FindingSource] = Field(default_factory=list)
    severity: FindingSeverity
    confidence: float = Field(ge=0.0, le=1.0)
    file_path: str = Field(min_length=1)
    line_start: int = Field(ge=1)
    line_end: int = Field(ge=1)
    description: str = Field(min_length=10)
    evidence: str = Field(min_length=1)
    recommendation: str = Field(min_length=1)
    is_actionable: bool = True

    @model_validator(mode="after")
    def validate_line_range(self):
        if self.line_end < self.line_start:
            raise ValueError(
                "line_end cannot be smaller than line_start"
            )

        if not self.sources:
            self.sources = [self.source]

        return self


class CodeReviewResult(BaseModel):
    findings: list[CodeFinding] = Field(default_factory=list)
    summary: str
