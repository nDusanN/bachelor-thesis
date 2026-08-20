"""Product-facing VS Code view model, derived from predictions only."""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import Field

from .common import PRODUCT_SCHEMA_VERSION, Severity, StrictModel
from .prediction import ReviewResult


class DiagnosticSeverity(str, Enum):
    ERROR = "error"
    WARNING = "warning"
    INFORMATION = "information"


class VSCodeRange(StrictModel):
    start_line: int = Field(ge=0)
    end_line: int = Field(ge=0)


class VSCodeDiagnostic(StrictModel):
    prediction_id: str
    code: str
    severity: DiagnosticSeverity
    range: VSCodeRange
    title: str
    message: str
    suggested_remediation: str


class VSCodeQualityFinding(StrictModel):
    finding_type: str
    range: VSCodeRange | None
    description: str
    evidence: str
    suggestion: str


class VSCodeReviewViewModel(StrictModel):
    schema_version: Literal["vscode-review-view-v1.0.0"]
    diagnostics: list[VSCodeDiagnostic]
    quality_findings: list[VSCodeQualityFinding]
    edge_case_notes: list[str]
    final_verdict: Literal["no_primary_issues", "primary_issues_found"]


_PRODUCT_SEVERITY = {
    Severity.CRITICAL: DiagnosticSeverity.ERROR,
    Severity.HIGH: DiagnosticSeverity.ERROR,
    Severity.MEDIUM: DiagnosticSeverity.WARNING,
    Severity.LOW: DiagnosticSeverity.INFORMATION,
}


def to_vscode_view_model(result: ReviewResult) -> VSCodeReviewViewModel:
    diagnostics = [
        VSCodeDiagnostic(
            prediction_id=f"PRED-{index:03d}",
            code=issue.issue_type.value,
            severity=_PRODUCT_SEVERITY[issue.severity],
            range=VSCodeRange(
                start_line=issue.line_start - 1,
                end_line=issue.line_end - 1,
            ),
            title=issue.description,
            message=issue.description,
            suggested_remediation=issue.suggestion,
        )
        for index, issue in enumerate(result.issues, start=1)
    ]
    edge_case_notes = [
        issue.trigger for issue in result.issues if issue.trigger is not None
    ]
    quality_findings = [
        VSCodeQualityFinding(
            finding_type=finding.finding_type.value,
            range=(
                VSCodeRange(
                    start_line=finding.line_start - 1,
                    end_line=finding.line_end - 1,
                )
                if finding.line_start is not None and finding.line_end is not None
                else None
            ),
            description=finding.description,
            evidence=finding.evidence,
            suggestion=finding.suggestion,
        )
        for finding in result.quality_findings
    ]
    return VSCodeReviewViewModel(
        schema_version=PRODUCT_SCHEMA_VERSION,
        diagnostics=diagnostics,
        quality_findings=quality_findings,
        edge_case_notes=edge_case_notes,
        final_verdict=(
            "primary_issues_found" if diagnostics else "no_primary_issues"
        ),
    )
