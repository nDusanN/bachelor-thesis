"""Shared, versioned issue vocabulary for predictions and reference labels."""

from __future__ import annotations

from enum import Enum
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field, model_validator


PREDICTION_SCHEMA_VERSION = "review-prediction-v1.0.0"
REFERENCE_SCHEMA_VERSION = "reference-annotation-v1.0.0"
PRODUCT_SCHEMA_VERSION = "vscode-review-view-v1.0.0"


class StrictModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        protected_namespaces=(),
        str_strip_whitespace=True,
        validate_assignment=True,
    )


class IssueCategory(str, Enum):
    CORRECTNESS = "correctness"
    RUNTIME = "runtime"
    PERFORMANCE = "performance"
    SECURITY = "security"


class IssueSubtype(str, Enum):
    WRONG_RESULT = "wrong_result"
    MISSING_REQUIRED_BEHAVIOR = "missing_required_behavior"
    BOUNDARY_CONDITION = "boundary_condition"
    STATE_MANAGEMENT = "state_management"
    SPECIFICATION_VIOLATION = "specification_violation"

    UNHANDLED_EXCEPTION = "unhandled_exception"
    NON_TERMINATION = "non_termination"
    INVALID_INPUT_HANDLING = "invalid_input_handling"
    RESOURCE_LEAK = "resource_leak"

    TIME_COMPLEXITY = "time_complexity"
    SPACE_COMPLEXITY = "space_complexity"
    AVOIDABLE_RECOMPUTATION = "avoidable_recomputation"

    INJECTION = "injection"
    PATH_TRAVERSAL = "path_traversal"
    UNSAFE_DESERIALIZATION = "unsafe_deserialization"
    SENSITIVE_DATA_EXPOSURE = "sensitive_data_exposure"
    INSECURE_RANDOMNESS = "insecure_randomness"


SUBTYPE_CATEGORIES: dict[IssueSubtype, IssueCategory] = {
    IssueSubtype.WRONG_RESULT: IssueCategory.CORRECTNESS,
    IssueSubtype.MISSING_REQUIRED_BEHAVIOR: IssueCategory.CORRECTNESS,
    IssueSubtype.BOUNDARY_CONDITION: IssueCategory.CORRECTNESS,
    IssueSubtype.STATE_MANAGEMENT: IssueCategory.CORRECTNESS,
    IssueSubtype.SPECIFICATION_VIOLATION: IssueCategory.CORRECTNESS,
    IssueSubtype.UNHANDLED_EXCEPTION: IssueCategory.RUNTIME,
    IssueSubtype.NON_TERMINATION: IssueCategory.RUNTIME,
    IssueSubtype.INVALID_INPUT_HANDLING: IssueCategory.RUNTIME,
    IssueSubtype.RESOURCE_LEAK: IssueCategory.RUNTIME,
    IssueSubtype.TIME_COMPLEXITY: IssueCategory.PERFORMANCE,
    IssueSubtype.SPACE_COMPLEXITY: IssueCategory.PERFORMANCE,
    IssueSubtype.AVOIDABLE_RECOMPUTATION: IssueCategory.PERFORMANCE,
    IssueSubtype.INJECTION: IssueCategory.SECURITY,
    IssueSubtype.PATH_TRAVERSAL: IssueCategory.SECURITY,
    IssueSubtype.UNSAFE_DESERIALIZATION: IssueCategory.SECURITY,
    IssueSubtype.SENSITIVE_DATA_EXPOSURE: IssueCategory.SECURITY,
    IssueSubtype.INSECURE_RANDOMNESS: IssueCategory.SECURITY,
}


class Severity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class SourceLocation(StrictModel):
    line_start: int = Field(ge=1)
    line_end: int = Field(ge=1)
    symbol: str | None = Field(default=None, min_length=1, max_length=200)

    @model_validator(mode="after")
    def validate_range(self) -> "SourceLocation":
        if self.line_end < self.line_start:
            raise ValueError("line_end must be greater than or equal to line_start")
        return self


class IssueTrigger(StrictModel):
    condition: str = Field(min_length=3)
    example_input: str | None = Field(default=None, min_length=1)


class IssueCore(StrictModel):
    """Fields shared by a model prediction and an accepted reference defect."""

    subtype_categories: ClassVar[dict[IssueSubtype, IssueCategory]] = SUBTYPE_CATEGORIES

    category: IssueCategory
    subtype: IssueSubtype
    severity: Severity
    severity_rationale: str = Field(min_length=5)
    location: SourceLocation
    title: str = Field(min_length=3, max_length=140)
    description: str = Field(min_length=10)
    evidence: str = Field(min_length=10)
    trigger: IssueTrigger | None = None
    expected_behavior: str = Field(min_length=3)
    observed_behavior: str = Field(min_length=3)
    suggested_remediation: str = Field(min_length=5)
    confidence: float = Field(ge=0.0, le=1.0)

    @model_validator(mode="after")
    def validate_taxonomy(self) -> "IssueCore":
        expected = self.subtype_categories[self.subtype]
        if self.category != expected:
            raise ValueError(
                f"subtype {self.subtype.value!r} belongs to category {expected.value!r}"
            )
        return self
