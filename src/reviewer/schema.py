"""Pydantic models defining the strict review output contract."""
from __future__ import annotations
from typing import List, Literal, Optional
from pydantic import BaseModel, Field

Severity = Literal["low", "medium", "high", "critical"]
IssueType = Literal["bug", "smell", "style", "performance", "security", "correctness"]


class ReviewIssue(BaseModel):
    issue_type: IssueType
    severity: Severity
    line_start: Optional[int] = Field(default=None, ge=1)
    line_end: Optional[int] = Field(default=None, ge=1)
    description: str
    explanation: str
    suggestion: str


class ReviewResult(BaseModel):
    """Top-level model the LLM is asked to produce."""
    issues: List[ReviewIssue] = Field(default_factory=list)


class GroundTruthIssue(BaseModel):
    issue_type: IssueType
    severity: Severity
    line_start: int
    line_end: int
    description: str


class GroundTruth(BaseModel):
    sample_id: str
    issues: List[GroundTruthIssue]
