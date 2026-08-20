"""Frozen schema for the LLM-assisted reference annotation dataset."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Literal

from pydantic import Field, field_validator, model_validator

from .common import (
    REFERENCE_SCHEMA_VERSION,
    IssueCore,
    SourceLocation,
    StrictModel,
)


ANNOTATION_GUIDELINE_VERSION = "annotation-guidelines-v1.1.0"
REFERENCE_PROMPT_VERSION = "reference-proposal-v1.1.0"
CRITIC_PROMPT_VERSION = "reference-critic-v1.1.0"
ADJUDICATOR_PROMPT_VERSION = "reference-adjudicator-v1.1.0"

PILOT_REFERENCE_PROMPT_VERSION = "reference-proposal-v1.0.0"
PILOT_CRITIC_PROMPT_VERSION = "reference-critic-v1.0.0"
PILOT_ADJUDICATOR_PROMPT_VERSION = "reference-adjudicator-v1.0.0"

SUPPORTED_REFERENCE_PROMPT_VERSIONS = {
    PILOT_REFERENCE_PROMPT_VERSION,
    REFERENCE_PROMPT_VERSION,
}
SUPPORTED_CRITIC_PROMPT_VERSIONS = {
    PILOT_CRITIC_PROMPT_VERSION,
    CRITIC_PROMPT_VERSION,
}
SUPPORTED_ADJUDICATOR_PROMPT_VERSIONS = {
    PILOT_ADJUDICATOR_PROMPT_VERSION,
    ADJUDICATOR_PROMPT_VERSION,
}


class SpecificationAvailability(str, Enum):
    AVAILABLE = "available"
    PARTIAL = "partial"
    UNAVAILABLE = "unavailable"


class AssignmentSpecification(StrictModel):
    availability: SpecificationAvailability
    summary: str | None = Field(default=None, min_length=5)
    source_reference: str | None = Field(default=None, min_length=3)
    notes: str | None = Field(default=None, min_length=3)

    @model_validator(mode="after")
    def validate_availability(self) -> "AssignmentSpecification":
        if self.availability != SpecificationAvailability.UNAVAILABLE and not self.summary:
            raise ValueError("available or partial specifications require a summary")
        if self.availability == SpecificationAvailability.UNAVAILABLE and not self.notes:
            raise ValueError("unavailable specifications require an explanatory note")
        return self


class EvaluationScope(str, Enum):
    CORE = "core"
    CONTEXT_STRESS = "context_stress"
    EXCLUDED = "excluded"


class LengthBand(str, Enum):
    SHORT = "short"
    MEDIUM = "medium"
    LONG = "long"


class ComplexityBand(str, Enum):
    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"
    UNKNOWN = "unknown"


class SampleEligibility(StrictModel):
    syntax_valid: bool
    scope: EvaluationScope
    reasons: list[str] = Field(default_factory=list)
    lines_of_code: int = Field(ge=1)
    length_band: LengthBand
    complexity_band: ComplexityBand
    academic_year: str | None = Field(default=None, min_length=4)

    @model_validator(mode="after")
    def validate_scope_and_length(self) -> "SampleEligibility":
        expected_band = (
            LengthBand.SHORT
            if self.lines_of_code <= 100
            else LengthBand.MEDIUM
            if self.lines_of_code <= 400
            else LengthBand.LONG
        )
        if self.length_band != expected_band:
            raise ValueError(
                f"length_band must be {expected_band.value!r} for {self.lines_of_code} lines"
            )
        if self.scope != EvaluationScope.CORE and not self.reasons:
            raise ValueError("context_stress and excluded samples require scope reasons")
        if self.scope != EvaluationScope.EXCLUDED and not self.syntax_valid:
            raise ValueError("syntax-invalid samples must be excluded")
        return self


class VerificationMethod(str, Enum):
    EXECUTION = "execution"
    TEST_CASE = "test_case"
    MANUAL_TRACE = "manual_trace"
    STATIC_ANALYSIS = "static_analysis"
    SPECIFICATION_COMPARISON = "specification_comparison"
    COMPLEXITY_ANALYSIS = "complexity_analysis"
    SECURITY_ANALYSIS = "security_analysis"


class VerificationStatus(str, Enum):
    VERIFIED = "verified"
    PARTIALLY_VERIFIED = "partially_verified"
    NOT_VERIFIED = "not_verified"


class IssueVerification(StrictModel):
    method: VerificationMethod
    status: VerificationStatus
    details: str = Field(min_length=10)


class SpecDependencyKind(str, Enum):
    INDEPENDENT = "independent"
    DEPENDENT = "dependent"


class SpecDependency(StrictModel):
    kind: SpecDependencyKind
    rationale: str = Field(min_length=5)
    specification_reference: str | None = Field(default=None, min_length=3)

    @model_validator(mode="after")
    def validate_reference(self) -> "SpecDependency":
        if self.kind == SpecDependencyKind.DEPENDENT and not self.specification_reference:
            raise ValueError("spec-dependent issues require a specification_reference")
        if self.kind == SpecDependencyKind.INDEPENDENT and self.specification_reference:
            raise ValueError("spec-independent issues cannot cite a specification_reference")
        return self


class PrimaryIssue(IssueCore):
    issue_id: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]*:PRI-[0-9]{3,}$")
    verification: IssueVerification
    spec_dependency: SpecDependency


class IssueOrigin(str, Enum):
    TEACHER_PROPOSAL = "teacher_proposal"
    CRITIC_OMISSION = "critic_omission"


class IssueDecision(str, Enum):
    ACCEPTED = "accepted"
    REJECTED = "rejected"


class AnnotatorRole(str, Enum):
    TEACHER = "teacher"
    CRITIC = "critic"
    ADJUDICATOR = "adjudicator"
    HUMAN_AUDITOR = "human_auditor"


class AnnotatorKind(str, Enum):
    LLM = "llm"
    HUMAN = "human"


class AnnotatorIdentity(StrictModel):
    role: AnnotatorRole
    kind: AnnotatorKind
    name: str = Field(min_length=2)
    model_identifier: str | None = Field(default=None, min_length=2)

    @model_validator(mode="after")
    def validate_model_identifier(self) -> "AnnotatorIdentity":
        if self.kind == AnnotatorKind.LLM and not self.model_identifier:
            raise ValueError("LLM annotators require model_identifier")
        if self.kind == AnnotatorKind.HUMAN and self.model_identifier:
            raise ValueError("human annotators cannot have model_identifier")
        return self


class AnnotationAction(str, Enum):
    TEACHER_PROPOSED = "teacher_proposed"
    CRITIC_CONFIRMED = "critic_confirmed"
    CRITIC_DISPUTED = "critic_disputed"
    CRITIC_OMISSION_ADDED = "critic_omission_added"
    ADJUDICATOR_ACCEPTED = "adjudicator_accepted"
    ADJUDICATOR_REJECTED = "adjudicator_rejected"
    HUMAN_CONFIRMED = "human_confirmed"
    HUMAN_CORRECTED = "human_corrected"


ACTION_ROLES: dict[AnnotationAction, AnnotatorRole] = {
    AnnotationAction.TEACHER_PROPOSED: AnnotatorRole.TEACHER,
    AnnotationAction.CRITIC_CONFIRMED: AnnotatorRole.CRITIC,
    AnnotationAction.CRITIC_DISPUTED: AnnotatorRole.CRITIC,
    AnnotationAction.CRITIC_OMISSION_ADDED: AnnotatorRole.CRITIC,
    AnnotationAction.ADJUDICATOR_ACCEPTED: AnnotatorRole.ADJUDICATOR,
    AnnotationAction.ADJUDICATOR_REJECTED: AnnotatorRole.ADJUDICATOR,
    AnnotationAction.HUMAN_CONFIRMED: AnnotatorRole.HUMAN_AUDITOR,
    AnnotationAction.HUMAN_CORRECTED: AnnotatorRole.HUMAN_AUDITOR,
}


def _require_timezone(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("timestamps must include a timezone")
    return value


class AnnotationEvent(StrictModel):
    event_id: str = Field(pattern=r"^EVT-[0-9]{3,}$")
    issue_id: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]*:PRI-[0-9]{3,}$")
    action: AnnotationAction
    actor: AnnotatorIdentity
    timestamp: datetime
    rationale: str = Field(min_length=5)

    _timestamp_timezone = field_validator("timestamp")(_require_timezone)

    @model_validator(mode="after")
    def validate_actor_role(self) -> "AnnotationEvent":
        expected_role = ACTION_ROLES[self.action]
        if self.actor.role != expected_role:
            raise ValueError(
                f"action {self.action.value!r} requires actor role {expected_role.value!r}"
            )
        return self


class PrimaryIssueRecord(StrictModel):
    issue: PrimaryIssue
    origin: IssueOrigin
    decision: IssueDecision
    history: list[AnnotationEvent] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_history(self) -> "PrimaryIssueRecord":
        if any(event.issue_id != self.issue.issue_id for event in self.history):
            raise ValueError("all issue history events must reference the record's issue_id")
        timestamps = [event.timestamp for event in self.history]
        if timestamps != sorted(timestamps):
            raise ValueError("issue history events must be in chronological order")
        action_stage = {
            AnnotationAction.TEACHER_PROPOSED: 0,
            AnnotationAction.CRITIC_CONFIRMED: 1,
            AnnotationAction.CRITIC_DISPUTED: 1,
            AnnotationAction.CRITIC_OMISSION_ADDED: 1,
            AnnotationAction.ADJUDICATOR_ACCEPTED: 2,
            AnnotationAction.ADJUDICATOR_REJECTED: 2,
            AnnotationAction.HUMAN_CONFIRMED: 3,
            AnnotationAction.HUMAN_CORRECTED: 3,
        }
        stages = [action_stage[event.action] for event in self.history]
        if stages != sorted(stages):
            raise ValueError("issue history actions must follow annotation stage order")
        actions = {event.action for event in self.history}
        if self.origin == IssueOrigin.TEACHER_PROPOSAL:
            required = {
                AnnotationAction.TEACHER_PROPOSED,
            }
            if not required.issubset(actions):
                raise ValueError("teacher-origin issues require a teacher_proposed event")
            if not actions.intersection(
                {AnnotationAction.CRITIC_CONFIRMED, AnnotationAction.CRITIC_DISPUTED}
            ):
                raise ValueError("teacher-origin issues require an independent critic decision")
        else:
            if AnnotationAction.CRITIC_OMISSION_ADDED not in actions:
                raise ValueError("critic omissions require a critic_omission_added event")

        if self.decision == IssueDecision.ACCEPTED:
            accepted = {
                AnnotationAction.CRITIC_CONFIRMED,
                AnnotationAction.CRITIC_OMISSION_ADDED,
                AnnotationAction.ADJUDICATOR_ACCEPTED,
                AnnotationAction.HUMAN_CONFIRMED,
                AnnotationAction.HUMAN_CORRECTED,
            }
            if not actions.intersection(accepted):
                raise ValueError("accepted issues require a confirming or accepting event")
            if self.issue.verification.status != VerificationStatus.VERIFIED:
                raise ValueError("accepted primary issues must be verified")
        elif AnnotationAction.ADJUDICATOR_REJECTED not in actions:
            raise ValueError("rejected issues require an adjudicator_rejected event")
        return self


class MaintainabilityCategory(str, Enum):
    DEAD_CODE = "dead_code"
    DUPLICATION = "duplication"
    EXCESSIVE_COMPLEXITY = "excessive_complexity"
    EXCESSIVE_LENGTH = "excessive_length"


class MaintainabilityRating(str, Enum):
    MINOR = "minor"
    MODERATE = "moderate"
    MAJOR = "major"


class MaintainabilityMeasurement(StrictModel):
    metric: str = Field(min_length=2)
    observed_value: float = Field(ge=0)
    threshold: float = Field(ge=0)
    method: str = Field(min_length=3)


class MaintainabilityFinding(StrictModel):
    finding_id: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]*:MAINT-[0-9]{3,}$")
    category: MaintainabilityCategory
    location: SourceLocation | None = None
    title: str = Field(min_length=3, max_length=140)
    description: str = Field(min_length=10)
    criterion: str = Field(min_length=10)
    evidence: str = Field(min_length=10)
    suggested_remediation: str = Field(min_length=5)
    rating: MaintainabilityRating | None = None
    measurement: MaintainabilityMeasurement | None = None
    confidence: float = Field(ge=0.0, le=1.0)

    @model_validator(mode="after")
    def validate_reproducible_rating(self) -> "MaintainabilityFinding":
        if self.rating is not None and self.measurement is None:
            raise ValueError("rated maintainability findings require a measurement")
        return self


class AnnotationPass(StrictModel):
    pass_id: str = Field(pattern=r"^PASS-[A-Z0-9-]+$")
    actor: AnnotatorIdentity
    prompt_version: str = Field(min_length=3)
    schema_version: Literal["reference-annotation-v1.0.0"]
    completed_at: datetime
    output_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")

    _completed_timezone = field_validator("completed_at")(_require_timezone)


class AdjudicationStatus(str, Enum):
    NOT_REQUIRED = "not_required"
    COMPLETED = "completed"


class HumanAuditStratum(str, Enum):
    RANDOM = "random"
    HIGH_DISAGREEMENT = "high_disagreement"
    VERIFIED_CLEAN = "verified_clean"
    LONG_OR_CONTEXT_STRESS = "long_or_context_stress"


class HumanAudit(StrictModel):
    audit_pass: AnnotationPass
    strata: list[HumanAuditStratum] = Field(min_length=1)
    blinded_to_model_outputs: bool
    outcome: Literal["confirmed", "corrected"]
    notes: str = Field(min_length=5)

    @model_validator(mode="after")
    def validate_human_pass(self) -> "HumanAudit":
        if self.audit_pass.actor.role != AnnotatorRole.HUMAN_AUDITOR:
            raise ValueError("human audit pass must use the human_auditor role")
        if self.audit_pass.actor.kind != AnnotatorKind.HUMAN:
            raise ValueError("human audit pass must identify a human actor")
        if not self.blinded_to_model_outputs:
            raise ValueError("reference audits must be blinded to evaluated model outputs")
        return self


class ReferenceProvenance(StrictModel):
    teacher_proposal: AnnotationPass
    critic_review: AnnotationPass
    adjudication_status: AdjudicationStatus
    adjudication_pass: AnnotationPass | None = None
    human_audit: HumanAudit | None = None

    @model_validator(mode="after")
    def validate_independent_passes(self) -> "ReferenceProvenance":
        if self.teacher_proposal.actor.role != AnnotatorRole.TEACHER:
            raise ValueError("teacher_proposal pass must use the teacher role")
        if self.critic_review.actor.role != AnnotatorRole.CRITIC:
            raise ValueError("critic_review pass must use the critic role")
        if self.teacher_proposal.actor.name == self.critic_review.actor.name:
            raise ValueError("teacher and critic must be independently identified")
        if self.critic_review.completed_at < self.teacher_proposal.completed_at:
            raise ValueError("critic review cannot complete before the teacher proposal")
        if self.adjudication_status == AdjudicationStatus.COMPLETED:
            if self.adjudication_pass is None:
                raise ValueError("completed adjudication requires adjudication_pass")
            if self.adjudication_pass.actor.role != AnnotatorRole.ADJUDICATOR:
                raise ValueError("adjudication_pass must use the adjudicator role")
            if (
                self.adjudication_pass.prompt_version
                not in SUPPORTED_ADJUDICATOR_PROMPT_VERSIONS
            ):
                raise ValueError("adjudication pass uses an unexpected prompt version")
            if self.adjudication_pass.completed_at < self.critic_review.completed_at:
                raise ValueError("adjudication cannot complete before critic review")
        elif self.adjudication_pass is not None:
            raise ValueError("not_required adjudication cannot include adjudication_pass")

        latest_automated_pass = (
            self.adjudication_pass.completed_at
            if self.adjudication_pass is not None
            else self.critic_review.completed_at
        )
        if (
            self.human_audit is not None
            and self.human_audit.audit_pass.completed_at < latest_automated_pass
        ):
            raise ValueError("human audit cannot complete before annotation passes")
        return self


class CleanStatus(str, Enum):
    CONTAINS_DEFECTS = "contains_defects"
    VERIFIED_CLEAN = "verified_clean"
    NOT_ASSESSED = "not_assessed"


class ReferenceAnnotation(StrictModel):
    schema_version: Literal["reference-annotation-v1.0.0"]
    guideline_version: Literal["annotation-guidelines-v1.1.0"]
    annotation_status: Literal["frozen"]
    sample_id: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]*$")
    code_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    specification: AssignmentSpecification
    eligibility: SampleEligibility
    clean_status: CleanStatus
    primary_issues: list[PrimaryIssueRecord] = Field(default_factory=list)
    maintainability_findings: list[MaintainabilityFinding] = Field(default_factory=list)
    provenance: ReferenceProvenance
    frozen_at: datetime

    _frozen_timezone = field_validator("frozen_at")(_require_timezone)

    @property
    def accepted_primary_issues(self) -> list[PrimaryIssue]:
        return [
            record.issue
            for record in self.primary_issues
            if record.decision == IssueDecision.ACCEPTED
        ]

    @model_validator(mode="after")
    def validate_reference_set(self) -> "ReferenceAnnotation":
        issue_ids = [record.issue.issue_id for record in self.primary_issues]
        finding_ids = [finding.finding_id for finding in self.maintainability_findings]
        event_ids = [
            event.event_id
            for record in self.primary_issues
            for event in record.history
        ]
        if len(issue_ids) != len(set(issue_ids)):
            raise ValueError("primary issue_id values must be unique")
        if len(finding_ids) != len(set(finding_ids)):
            raise ValueError("maintainability finding_id values must be unique")
        if len(event_ids) != len(set(event_ids)):
            raise ValueError("annotation event_id values must be unique")
        if any(not issue_id.startswith(f"{self.sample_id}:") for issue_id in issue_ids):
            raise ValueError("primary issue IDs must be namespaced by sample_id")
        if any(
            not finding_id.startswith(f"{self.sample_id}:")
            for finding_id in finding_ids
        ):
            raise ValueError("maintainability IDs must be namespaced by sample_id")

        accepted = self.accepted_primary_issues
        if self.clean_status == CleanStatus.VERIFIED_CLEAN and accepted:
            raise ValueError("verified_clean samples cannot contain accepted primary issues")
        if self.clean_status == CleanStatus.CONTAINS_DEFECTS and not accepted:
            raise ValueError("contains_defects requires at least one accepted primary issue")
        if self.clean_status == CleanStatus.NOT_ASSESSED:
            if self.eligibility.scope != EvaluationScope.EXCLUDED:
                raise ValueError("only excluded samples may use clean_status=not_assessed")
            if accepted:
                raise ValueError("not_assessed samples cannot contain accepted issues")
        if (
            not accepted
            and self.clean_status != CleanStatus.VERIFIED_CLEAN
            and self.eligibility.scope != EvaluationScope.EXCLUDED
        ):
            raise ValueError("scored samples without accepted issues must be verified_clean")

        if self.specification.availability == SpecificationAvailability.UNAVAILABLE:
            speculative = [
                issue.issue_id
                for issue in accepted
                if issue.spec_dependency.kind == SpecDependencyKind.DEPENDENT
            ]
            if speculative:
                raise ValueError(
                    "spec-dependent primary issues are forbidden without an assignment "
                    f"specification: {', '.join(speculative)}"
                )

        has_adjudication = any(
            event.action
            in {
                AnnotationAction.ADJUDICATOR_ACCEPTED,
                AnnotationAction.ADJUDICATOR_REJECTED,
            }
            for record in self.primary_issues
            for event in record.history
        )
        expected_status = (
            AdjudicationStatus.COMPLETED
            if has_adjudication
            else AdjudicationStatus.NOT_REQUIRED
        )
        if self.provenance.adjudication_status != expected_status:
            raise ValueError(
                f"adjudication_status must be {expected_status.value!r} for issue history"
            )
        if (
            self.provenance.teacher_proposal.prompt_version
            not in SUPPORTED_REFERENCE_PROMPT_VERSIONS
        ):
            raise ValueError("teacher proposal uses an unexpected prompt version")
        if (
            self.provenance.critic_review.prompt_version
            not in SUPPORTED_CRITIC_PROMPT_VERSIONS
        ):
            raise ValueError("critic review uses an unexpected prompt version")
        if self.frozen_at < self.provenance.teacher_proposal.completed_at:
            raise ValueError("frozen_at cannot precede the teacher proposal")
        if self.frozen_at < self.provenance.critic_review.completed_at:
            raise ValueError("frozen_at cannot precede the critic review")
        if (
            self.provenance.adjudication_pass is not None
            and self.frozen_at < self.provenance.adjudication_pass.completed_at
        ):
            raise ValueError("frozen_at cannot precede adjudication")
        if (
            self.provenance.human_audit is not None
            and self.frozen_at
            < self.provenance.human_audit.audit_pass.completed_at
        ):
            raise ValueError("frozen_at cannot precede human audit")

        teacher_completed = self.provenance.teacher_proposal.completed_at
        critic_completed = self.provenance.critic_review.completed_at
        adjudication_completed = (
            self.provenance.adjudication_pass.completed_at
            if self.provenance.adjudication_pass is not None
            else None
        )
        audit_completed = (
            self.provenance.human_audit.audit_pass.completed_at
            if self.provenance.human_audit is not None
            else None
        )
        for record in self.primary_issues:
            for event in record.history:
                if event.timestamp > self.frozen_at:
                    raise ValueError("annotation events cannot occur after frozen_at")
                if event.actor.role == AnnotatorRole.TEACHER:
                    if event.timestamp > teacher_completed:
                        raise ValueError("teacher events cannot occur after teacher pass")
                elif event.actor.role == AnnotatorRole.CRITIC:
                    if not teacher_completed <= event.timestamp <= critic_completed:
                        raise ValueError(
                            "critic events must occur after teacher pass and "
                            "before critic completion"
                        )
                elif event.actor.role == AnnotatorRole.ADJUDICATOR:
                    if adjudication_completed is None:
                        raise ValueError(
                            "adjudicator events require a recorded adjudication pass"
                        )
                    if not critic_completed <= event.timestamp <= adjudication_completed:
                        raise ValueError(
                            "adjudicator events must occur after critic review and "
                            "before adjudication completion"
                        )
                elif event.actor.role == AnnotatorRole.HUMAN_AUDITOR:
                    start = adjudication_completed or critic_completed
                    if audit_completed is None:
                        raise ValueError("human events require a recorded human audit")
                    if not start <= event.timestamp <= audit_completed:
                        raise ValueError(
                            "human events must occur after annotation and before "
                            "audit completion"
                        )
        return self


class TeacherProposal(StrictModel):
    """Private GPT-5.6 Sol output before independent criticism."""

    schema_version: Literal["reference-annotation-v1.0.0"]
    prompt_version: Literal[
        "reference-proposal-v1.0.0",
        "reference-proposal-v1.1.0",
    ]
    sample_id: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]*$")
    code_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    specification: AssignmentSpecification
    eligibility: SampleEligibility
    proposed_clean_status: CleanStatus
    proposed_primary_issues: list[PrimaryIssue] = Field(default_factory=list)
    maintainability_findings: list[MaintainabilityFinding] = Field(default_factory=list)
    completed_at: datetime

    _proposal_timezone = field_validator("completed_at")(_require_timezone)

    @model_validator(mode="after")
    def validate_proposal(self) -> "TeacherProposal":
        issue_ids = [issue.issue_id for issue in self.proposed_primary_issues]
        if len(issue_ids) != len(set(issue_ids)):
            raise ValueError("teacher proposal issue IDs must be unique")
        if any(not issue_id.startswith(f"{self.sample_id}:") for issue_id in issue_ids):
            raise ValueError("teacher proposal issue IDs must be namespaced by sample_id")
        if self.proposed_clean_status == CleanStatus.VERIFIED_CLEAN and issue_ids:
            raise ValueError("a proposed clean sample cannot contain primary issues")
        if self.proposed_clean_status == CleanStatus.CONTAINS_DEFECTS and not issue_ids:
            raise ValueError("a proposed defective sample requires primary issues")
        if (
            self.specification.availability == SpecificationAvailability.UNAVAILABLE
            and any(
                issue.spec_dependency.kind == SpecDependencyKind.DEPENDENT
                for issue in self.proposed_primary_issues
            )
        ):
            raise ValueError(
                "teacher cannot propose spec-dependent issues without a specification"
            )
        return self


class CriticRecommendation(str, Enum):
    CONFIRM = "confirm"
    REVISE = "revise"
    REJECT = "reject"


class CriticIssueReview(StrictModel):
    issue_id: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]*:PRI-[0-9]{3,}$")
    recommendation: CriticRecommendation
    rationale: str = Field(min_length=10)
    suggested_revision: PrimaryIssue | None = None

    @model_validator(mode="after")
    def validate_revision(self) -> "CriticIssueReview":
        if self.recommendation == CriticRecommendation.REVISE:
            if self.suggested_revision is None:
                raise ValueError("revise recommendations require suggested_revision")
            if self.suggested_revision.issue_id != self.issue_id:
                raise ValueError("suggested revisions must preserve stable issue_id")
        elif self.suggested_revision is not None:
            raise ValueError("only revise recommendations may include suggested_revision")
        return self


class CriticReview(StrictModel):
    """Private Claude Opus review of one teacher proposal."""

    schema_version: Literal["reference-annotation-v1.0.0"]
    prompt_version: Literal[
        "reference-critic-v1.0.0",
        "reference-critic-v1.1.0",
    ]
    sample_id: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]*$")
    code_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    independent_assessment: str = Field(min_length=20)
    issue_reviews: list[CriticIssueReview] = Field(default_factory=list)
    omissions: list[PrimaryIssue] = Field(default_factory=list)
    clean_assessment: CleanStatus
    completed_at: datetime

    _critic_timezone = field_validator("completed_at")(_require_timezone)

    @model_validator(mode="after")
    def validate_critic_review(self) -> "CriticReview":
        reviewed_ids = [review.issue_id for review in self.issue_reviews]
        omission_ids = [issue.issue_id for issue in self.omissions]
        if len(reviewed_ids) != len(set(reviewed_ids)):
            raise ValueError("critic issue reviews must be unique")
        if len(omission_ids) != len(set(omission_ids)):
            raise ValueError("critic omission IDs must be unique")
        if set(reviewed_ids) & set(omission_ids):
            raise ValueError("an issue cannot be both reviewed and added as an omission")
        all_ids = reviewed_ids + omission_ids
        if any(not issue_id.startswith(f"{self.sample_id}:") for issue_id in all_ids):
            raise ValueError("critic issue IDs must be namespaced by sample_id")
        return self


class AdjudicationDecision(StrictModel):
    issue_id: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]*:PRI-[0-9]{3,}$")
    decision: IssueDecision
    rationale: str = Field(min_length=10)
    final_issue: PrimaryIssue | None = None

    @model_validator(mode="after")
    def validate_final_issue(self) -> "AdjudicationDecision":
        if self.decision == IssueDecision.ACCEPTED:
            if self.final_issue is None:
                raise ValueError("accepted adjudications require the final issue")
            if self.final_issue.issue_id != self.issue_id:
                raise ValueError("adjudication must preserve stable issue_id")
        elif self.final_issue is not None:
            raise ValueError("rejected adjudications cannot include final_issue")
        return self


class AdjudicationReview(StrictModel):
    """Private Gemini pilot output for unresolved calibration disagreements."""

    schema_version: Literal["reference-annotation-v1.0.0"]
    prompt_version: Literal[
        "reference-adjudicator-v1.0.0",
        "reference-adjudicator-v1.1.0",
    ]
    sample_id: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]*$")
    code_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    decisions: list[AdjudicationDecision] = Field(min_length=1)
    completed_at: datetime

    _adjudication_timezone = field_validator("completed_at")(_require_timezone)

    @model_validator(mode="after")
    def validate_adjudication(self) -> "AdjudicationReview":
        issue_ids = [decision.issue_id for decision in self.decisions]
        if len(issue_ids) != len(set(issue_ids)):
            raise ValueError("adjudication decision IDs must be unique")
        if any(not issue_id.startswith(f"{self.sample_id}:") for issue_id in issue_ids):
            raise ValueError("adjudication IDs must be namespaced by sample_id")
        return self


assert REFERENCE_SCHEMA_VERSION == "reference-annotation-v1.0.0"
