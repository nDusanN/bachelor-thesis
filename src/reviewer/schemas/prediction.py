"""Compact schema emitted by evaluated local models."""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import Field, model_validator

from .common import PREDICTION_SCHEMA_VERSION, Severity, StrictModel


class PredictionIssueType(str, Enum):
    CORRECTNESS = "correctness"
    RUNTIME = "runtime"
    PERFORMANCE = "performance"
    SECURITY = "security"


class ReviewIssue(StrictModel):
    issue_type: PredictionIssueType
    severity: Severity
    line_start: int = Field(ge=1)
    line_end: int = Field(ge=1)
    description: str = Field(min_length=5)
    evidence: str = Field(min_length=10)
    trigger: str | None = Field(min_length=3)
    suggestion: str = Field(min_length=5)

    @model_validator(mode="after")
    def validate_range(self) -> "ReviewIssue":
        if self.line_end < self.line_start:
            raise ValueError("line_end must be greater than or equal to line_start")
        return self


class QualityFindingType(str, Enum):
    DEAD_CODE = "dead_code"
    DUPLICATION = "duplication"
    EXCESSIVE_COMPLEXITY = "excessive_complexity"
    EXCESSIVE_LENGTH = "excessive_length"


class QualityFinding(StrictModel):
    finding_type: QualityFindingType
    line_start: int | None = Field(default=None, ge=1)
    line_end: int | None = Field(default=None, ge=1)
    description: str = Field(min_length=5)
    evidence: str = Field(min_length=10)
    suggestion: str = Field(min_length=5)

    @model_validator(mode="after")
    def validate_optional_range(self) -> "QualityFinding":
        if (self.line_start is None) != (self.line_end is None):
            raise ValueError("quality finding line_start and line_end must appear together")
        if (
            self.line_start is not None
            and self.line_end is not None
            and self.line_end < self.line_start
        ):
            raise ValueError("line_end must be greater than or equal to line_start")
        return self


class ReviewResult(StrictModel):
    schema_version: Literal["review-prediction-v1.0.0"]
    issues: list[ReviewIssue]
    quality_findings: list[QualityFinding]


assert PREDICTION_SCHEMA_VERSION == "review-prediction-v1.0.0"
