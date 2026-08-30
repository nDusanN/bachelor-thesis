"""Compact, provenance-verifiable few-shot exemplar contract."""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import AwareDatetime, ConfigDict, Field, model_validator

from .common import StrictModel
from .prediction import PredictionIssueType, ReviewResult


FEW_SHOT_EXEMPLAR_SCHEMA_VERSION = "few-shot-exemplar-v1.0.0"
MAX_EXEMPLAR_SNIPPET_CHARS = 1500
MAX_EXEMPLAR_SOURCE_LINES = 50


class ExemplarRole(str, Enum):
    CLEAN = "clean"
    CORRECTNESS = "correctness"
    RUNTIME = "runtime"


class ExemplarSelectionKind(str, Enum):
    LINE_RANGE = "line_range"
    AST_SYMBOL = "ast_symbol"


class ExemplarSelection(StrictModel):
    kind: ExemplarSelectionKind
    line_start: int = Field(ge=1)
    line_end: int = Field(ge=1)
    symbol: str | None = Field(default=None, min_length=1, max_length=200)

    @model_validator(mode="after")
    def validate_selection(self) -> "ExemplarSelection":
        if self.line_end < self.line_start:
            raise ValueError("line_end must be greater than or equal to line_start")
        if self.line_end - self.line_start + 1 > MAX_EXEMPLAR_SOURCE_LINES:
            raise ValueError(
                f"compact exemplars may span at most {MAX_EXEMPLAR_SOURCE_LINES} lines"
            )
        if self.kind == ExemplarSelectionKind.AST_SYMBOL and self.symbol is None:
            raise ValueError("AST-symbol selections require symbol")
        if self.kind == ExemplarSelectionKind.LINE_RANGE and self.symbol is not None:
            raise ValueError("line-range selections cannot include symbol")
        return self


class ExemplarVerification(StrictModel):
    status: Literal["independently_verified"]
    verifier: str = Field(min_length=2)
    method: Literal["execution", "test_case", "manual_trace", "static_analysis"]
    rationale: str = Field(min_length=10)
    verified_at: AwareDatetime


class CompactFewShotExemplar(StrictModel):
    model_config = ConfigDict(
        **{
            **StrictModel.model_config,
            "str_strip_whitespace": False,
        }
    )

    schema_version: Literal["few-shot-exemplar-v1.0.0"]
    exemplar_id: str = Field(pattern=r"^EX-[A-Z0-9-]+$")
    role: ExemplarRole
    parent_sample_id: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]*$")
    parent_code_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    selection: ExemplarSelection
    snippet: str = Field(min_length=1, max_length=MAX_EXEMPLAR_SNIPPET_CHARS)
    snippet_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    verification: ExemplarVerification
    prediction: ReviewResult

    @model_validator(mode="after")
    def validate_role_balance(self) -> "CompactFewShotExemplar":
        if self.prediction.quality_findings:
            raise ValueError("few-shot exemplars cannot contain quality findings")
        issues = self.prediction.issues
        if self.role == ExemplarRole.CLEAN:
            if issues:
                raise ValueError("clean exemplar prediction must contain issues=[]")
        else:
            expected = (
                PredictionIssueType.CORRECTNESS
                if self.role == ExemplarRole.CORRECTNESS
                else PredictionIssueType.RUNTIME
            )
            if len(issues) != 1 or issues[0].issue_type != expected:
                raise ValueError(
                    f"{self.role.value} exemplar requires exactly one "
                    f"{expected.value} issue"
                )
            issue = issues[0]
            if (
                issue.line_start < self.selection.line_start
                or issue.line_end > self.selection.line_end
            ):
                raise ValueError(
                    "exemplar prediction location must stay within selected source"
                )
        return self
