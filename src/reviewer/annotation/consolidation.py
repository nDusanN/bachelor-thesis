"""Fail-closed consolidation of proposal, criticism, and adjudication stages."""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from ..schemas.reference import (
    ADJUDICATOR_PROMPT_VERSION,
    ANNOTATION_GUIDELINE_VERSION,
    CRITIC_PROMPT_VERSION,
    REFERENCE_PROMPT_VERSION,
    AnnotationAction,
    AnnotationEvent,
    AnnotationPass,
    AnnotatorIdentity,
    AnnotatorKind,
    AnnotatorRole,
    AdjudicationReview,
    AdjudicationStatus,
    CleanStatus,
    CriticIssueReview,
    CriticRecommendation,
    CriticReview,
    EvaluationScope,
    IssueDecision,
    IssueOrigin,
    PrimaryIssue,
    PrimaryIssueRecord,
    ReferenceAnnotation,
    ReferenceProvenance,
    TeacherProposal,
    AdjudicationDecision,
)


DEFAULT_TEACHER = AnnotatorIdentity(
    role=AnnotatorRole.TEACHER,
    kind=AnnotatorKind.LLM,
    name="GPT-5.6 Sol",
    model_identifier="gpt-5.6-sol",
)
DEFAULT_CRITIC = AnnotatorIdentity(
    role=AnnotatorRole.CRITIC,
    kind=AnnotatorKind.LLM,
    name="Claude Opus",
    model_identifier="claude-opus-5",
)
DEFAULT_ADJUDICATOR = AnnotatorIdentity(
    role=AnnotatorRole.ADJUDICATOR,
    kind=AnnotatorKind.LLM,
    name="Gemini",
    model_identifier="gemini-model-not-recorded",
)


class ConsolidationError(ValueError):
    """Raised when stage artifacts cannot produce a defensible frozen reference."""


@dataclass(frozen=True)
class ConsolidationSummary:
    sample_count: int
    accepted_issue_count: int
    rejected_issue_count: int
    clean_sample_count: int
    defective_sample_count: int
    adjudicated_candidate_count: int


ModelT = TypeVar("ModelT", bound=BaseModel)


def canonical_model_sha256(model: BaseModel) -> str:
    payload = json.dumps(
        model.model_dump(mode="json"),
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _pass_id(role: str, sample_id: str) -> str:
    normalized = re.sub(r"[^A-Z0-9]+", "-", sample_id.upper()).strip("-")
    return f"PASS-{role}-{normalized}"


def _annotation_pass(
    *,
    role: str,
    sample_id: str,
    actor: AnnotatorIdentity,
    prompt_version: str,
    completed_at: datetime,
    artifact: BaseModel,
) -> AnnotationPass:
    return AnnotationPass(
        pass_id=_pass_id(role, sample_id),
        actor=actor,
        prompt_version=prompt_version,
        schema_version="reference-annotation-v1.0.0",
        completed_at=completed_at,
        output_sha256=canonical_model_sha256(artifact),
    )


def _event_factory():
    counter = 0

    def make_event(
        *,
        issue_id: str,
        action: AnnotationAction,
        actor: AnnotatorIdentity,
        timestamp: datetime,
        rationale: str,
    ) -> AnnotationEvent:
        nonlocal counter
        counter += 1
        return AnnotationEvent(
            event_id=f"EVT-{counter:03d}",
            issue_id=issue_id,
            action=action,
            actor=actor,
            timestamp=timestamp,
            rationale=rationale,
        )

    return make_event


def _validate_stage_identity(
    proposal: TeacherProposal,
    critic: CriticReview,
    adjudication: AdjudicationReview | None,
) -> None:
    if critic.sample_id != proposal.sample_id:
        raise ConsolidationError("teacher and critic sample_id values do not match")
    if critic.code_sha256 != proposal.code_sha256:
        raise ConsolidationError("teacher and critic code_sha256 values do not match")
    if critic.completed_at < proposal.completed_at:
        raise ConsolidationError("critic review predates the teacher proposal")
    if adjudication is not None:
        if adjudication.sample_id != proposal.sample_id:
            raise ConsolidationError(
                "adjudication and proposal sample_id values do not match"
            )
        if adjudication.code_sha256 != proposal.code_sha256:
            raise ConsolidationError(
                "adjudication and proposal code_sha256 values do not match"
            )
        if adjudication.completed_at < critic.completed_at:
            raise ConsolidationError("adjudication predates the critic review")


def _validate_critic_coverage(
    proposal: TeacherProposal,
    critic: CriticReview,
) -> tuple[
    dict[str, PrimaryIssue],
    dict[str, CriticIssueReview],
    dict[str, PrimaryIssue],
]:
    proposed = {issue.issue_id: issue for issue in proposal.proposed_primary_issues}
    reviews = {review.issue_id: review for review in critic.issue_reviews}
    omissions = {issue.issue_id: issue for issue in critic.omissions}
    if set(reviews) != set(proposed):
        missing = sorted(set(proposed) - set(reviews))
        extra = sorted(set(reviews) - set(proposed))
        raise ConsolidationError(
            "critic issue coverage must exactly match teacher proposals; "
            f"missing={missing}, extra={extra}"
        )
    if set(omissions) & set(proposed):
        raise ConsolidationError("critic omission IDs overlap teacher proposal IDs")

    critic_detects_defects = bool(omissions) or any(
        review.recommendation
        in {CriticRecommendation.CONFIRM, CriticRecommendation.REVISE}
        for review in critic.issue_reviews
    )
    if (
        critic.clean_assessment == CleanStatus.VERIFIED_CLEAN
        and critic_detects_defects
    ):
        raise ConsolidationError(
            "critic clean assessment conflicts with confirmed, revised, or omitted issues"
        )
    if (
        critic.clean_assessment == CleanStatus.CONTAINS_DEFECTS
        and not critic_detects_defects
    ):
        raise ConsolidationError(
            "critic defective assessment has no confirmed, revised, or omitted issue"
        )
    return proposed, reviews, omissions


def _required_adjudication_candidates(
    proposed: dict[str, PrimaryIssue],
    reviews: dict[str, CriticIssueReview],
) -> dict[str, PrimaryIssue]:
    unresolved: dict[str, PrimaryIssue] = {}
    for issue_id, review in reviews.items():
        recommendation = review.recommendation
        if recommendation == CriticRecommendation.REVISE:
            assert review.suggested_revision is not None
            unresolved[issue_id] = review.suggested_revision
        elif recommendation == CriticRecommendation.REJECT:
            unresolved[issue_id] = proposed[issue_id]
    return unresolved


def _validate_adjudication_coverage(
    required: dict[str, PrimaryIssue],
    omissions: dict[str, PrimaryIssue],
    adjudication: AdjudicationReview | None,
) -> tuple[dict[str, AdjudicationDecision], dict[str, PrimaryIssue]]:
    if required and adjudication is None:
        raise ConsolidationError(
            "unresolved critic disagreements require adjudication: "
            f"{sorted(required)}"
        )
    if adjudication is None:
        return {}, {}

    decisions = {decision.issue_id: decision for decision in adjudication.decisions}
    allowed = {**required, **omissions}
    if not set(required).issubset(decisions):
        missing = sorted(set(required) - set(decisions))
        raise ConsolidationError(
            "adjudication omits required critic disagreements; "
            f"missing={missing}"
        )
    extra = sorted(set(decisions) - set(allowed))
    if extra:
        raise ConsolidationError(
            "adjudication contains candidates that were neither critic "
            f"disagreements nor omissions; extra={extra}"
        )
    disputed = {issue_id: allowed[issue_id] for issue_id in decisions}
    return decisions, disputed


def consolidate_reference(
    proposal: TeacherProposal,
    critic: CriticReview,
    adjudication: AdjudicationReview | None = None,
    *,
    teacher_actor: AnnotatorIdentity = DEFAULT_TEACHER,
    critic_actor: AnnotatorIdentity = DEFAULT_CRITIC,
    adjudicator_actor: AnnotatorIdentity = DEFAULT_ADJUDICATOR,
) -> ReferenceAnnotation:
    """Consolidate one sample without auto-accepting any disagreement."""

    _validate_stage_identity(proposal, critic, adjudication)
    proposed, reviews, omissions = _validate_critic_coverage(proposal, critic)
    required = _required_adjudication_candidates(proposed, reviews)
    decisions, disputed = _validate_adjudication_coverage(
        required,
        omissions,
        adjudication,
    )
    make_event = _event_factory()
    records: list[PrimaryIssueRecord] = []

    for proposed_issue in proposal.proposed_primary_issues:
        review = reviews[proposed_issue.issue_id]
        history = [
            make_event(
                issue_id=proposed_issue.issue_id,
                action=AnnotationAction.TEACHER_PROPOSED,
                actor=teacher_actor,
                timestamp=proposal.completed_at,
                rationale="Teacher proposed the issue in the recorded proposal pass.",
            )
        ]
        if review.recommendation == CriticRecommendation.CONFIRM:
            history.append(
                make_event(
                    issue_id=proposed_issue.issue_id,
                    action=AnnotationAction.CRITIC_CONFIRMED,
                    actor=critic_actor,
                    timestamp=critic.completed_at,
                    rationale=review.rationale,
                )
            )
            records.append(
                PrimaryIssueRecord(
                    issue=proposed_issue,
                    origin=IssueOrigin.TEACHER_PROPOSAL,
                    decision=IssueDecision.ACCEPTED,
                    history=history,
                )
            )
            continue

        history.append(
            make_event(
                issue_id=proposed_issue.issue_id,
                action=AnnotationAction.CRITIC_DISPUTED,
                actor=critic_actor,
                timestamp=critic.completed_at,
                rationale=review.rationale,
            )
        )
        assert adjudication is not None
        decision = decisions[proposed_issue.issue_id]
        history.append(
            make_event(
                issue_id=proposed_issue.issue_id,
                action=(
                    AnnotationAction.ADJUDICATOR_ACCEPTED
                    if decision.decision == IssueDecision.ACCEPTED
                    else AnnotationAction.ADJUDICATOR_REJECTED
                ),
                actor=adjudicator_actor,
                timestamp=adjudication.completed_at,
                rationale=decision.rationale,
            )
        )
        candidate = disputed[proposed_issue.issue_id]
        records.append(
            PrimaryIssueRecord(
                issue=decision.final_issue or candidate,
                origin=IssueOrigin.TEACHER_PROPOSAL,
                decision=decision.decision,
                history=history,
            )
        )

    for omission in critic.omissions:
        history = [
            make_event(
                issue_id=omission.issue_id,
                action=AnnotationAction.CRITIC_OMISSION_ADDED,
                actor=critic_actor,
                timestamp=critic.completed_at,
                rationale="Critic added this issue during the independent omission search.",
            )
        ]
        decision = decisions.get(omission.issue_id)
        if decision is not None:
            assert adjudication is not None
            history.append(
                make_event(
                    issue_id=omission.issue_id,
                    action=(
                        AnnotationAction.ADJUDICATOR_ACCEPTED
                        if decision.decision == IssueDecision.ACCEPTED
                        else AnnotationAction.ADJUDICATOR_REJECTED
                    ),
                    actor=adjudicator_actor,
                    timestamp=adjudication.completed_at,
                    rationale=decision.rationale,
                )
            )
        final_issue = (
            decision.final_issue
            if decision is not None and decision.final_issue is not None
            else omission
        )
        records.append(
            PrimaryIssueRecord(
                issue=final_issue,
                origin=IssueOrigin.CRITIC_OMISSION,
                decision=(
                    decision.decision
                    if decision is not None
                    else IssueDecision.ACCEPTED
                ),
                history=history,
            )
        )

    accepted_count = sum(
        record.decision == IssueDecision.ACCEPTED for record in records
    )
    if proposal.eligibility.scope == EvaluationScope.EXCLUDED:
        clean_status = CleanStatus.NOT_ASSESSED
    elif accepted_count:
        clean_status = CleanStatus.CONTAINS_DEFECTS
    else:
        clean_status = CleanStatus.VERIFIED_CLEAN

    provenance = ReferenceProvenance(
        teacher_proposal=_annotation_pass(
            role="TEACHER",
            sample_id=proposal.sample_id,
            actor=teacher_actor,
            prompt_version=proposal.prompt_version,
            completed_at=proposal.completed_at,
            artifact=proposal,
        ),
        critic_review=_annotation_pass(
            role="CRITIC",
            sample_id=proposal.sample_id,
            actor=critic_actor,
            prompt_version=critic.prompt_version,
            completed_at=critic.completed_at,
            artifact=critic,
        ),
        adjudication_status=(
            AdjudicationStatus.COMPLETED
            if adjudication is not None
            else AdjudicationStatus.NOT_REQUIRED
        ),
        adjudication_pass=(
            _annotation_pass(
                role="ADJUDICATOR",
                sample_id=proposal.sample_id,
                actor=adjudicator_actor,
                prompt_version=adjudication.prompt_version,
                completed_at=adjudication.completed_at,
                artifact=adjudication,
            )
            if adjudication is not None
            else None
        ),
        human_audit=None,
    )
    frozen_at = (
        adjudication.completed_at
        if adjudication is not None
        else critic.completed_at
    )
    try:
        return ReferenceAnnotation(
            schema_version="reference-annotation-v1.0.0",
            guideline_version=ANNOTATION_GUIDELINE_VERSION,
            annotation_status="frozen",
            sample_id=proposal.sample_id,
            code_sha256=proposal.code_sha256,
            specification=proposal.specification,
            eligibility=proposal.eligibility,
            clean_status=clean_status,
            primary_issues=records,
            maintainability_findings=proposal.maintainability_findings,
            provenance=provenance,
            frozen_at=frozen_at,
        )
    except ValidationError as error:
        raise ConsolidationError(
            f"consolidated reference for {proposal.sample_id} is invalid: {error}"
        ) from error


def _load_jsonl_models(path: Path, model_type: type[ModelT]) -> dict[str, ModelT]:
    records: dict[str, ModelT] = {}
    try:
        stream = path.open(encoding="utf-8")
    except OSError as error:
        raise ConsolidationError(f"cannot open {path}: {error}") from error
    with stream:
        for line_number, line in enumerate(stream, start=1):
            if not line.strip():
                raise ConsolidationError(f"{path}:{line_number}: blank JSONL record")
            try:
                raw = json.loads(line)
                model = model_type.model_validate(raw)
            except (json.JSONDecodeError, ValidationError) as error:
                raise ConsolidationError(
                    f"{path}:{line_number}: invalid {model_type.__name__}: {error}"
                ) from error
            sample_id = getattr(model, "sample_id")
            if sample_id in records:
                raise ConsolidationError(
                    f"{path}:{line_number}: duplicate sample_id {sample_id!r}"
                )
            records[sample_id] = model
    return records


def _load_sample_hashes(path: Path) -> dict[str, str]:
    samples: dict[str, str] = {}
    try:
        stream = path.open(encoding="utf-8")
    except OSError as error:
        raise ConsolidationError(f"cannot open {path}: {error}") from error
    with stream:
        for line_number, line in enumerate(stream, start=1):
            if not line.strip():
                raise ConsolidationError(f"{path}:{line_number}: blank JSONL record")
            try:
                record = json.loads(line)
            except json.JSONDecodeError as error:
                raise ConsolidationError(
                    f"{path}:{line_number}: invalid JSON: {error}"
                ) from error
            sample_id = record.get("sample_id")
            code = record.get("code")
            declared_hash = record.get("code_sha256")
            if not all(isinstance(value, str) for value in (sample_id, code, declared_hash)):
                raise ConsolidationError(
                    f"{path}:{line_number}: sample_id, code, and code_sha256 are required"
                )
            actual_hash = hashlib.sha256(code.encode("utf-8")).hexdigest()
            if declared_hash != actual_hash:
                raise ConsolidationError(
                    f"{path}:{line_number}: code_sha256 does not match code"
                )
            if sample_id in samples:
                raise ConsolidationError(
                    f"{path}:{line_number}: duplicate sample_id {sample_id!r}"
                )
            samples[sample_id] = declared_hash
    return samples


def _validate_batch_coverage(
    *,
    sample_hashes: dict[str, str],
    proposals: dict[str, TeacherProposal],
    critics: dict[str, CriticReview],
    adjudications: dict[str, AdjudicationReview],
    expected_count: int,
) -> None:
    if len(sample_hashes) != expected_count:
        raise ConsolidationError(
            f"expected {expected_count} source samples, found {len(sample_hashes)}"
        )
    expected_ids = set(sample_hashes)
    for label, records in (
        ("teacher proposals", proposals),
        ("critic reviews", critics),
    ):
        if set(records) != expected_ids:
            missing = sorted(expected_ids - set(records))
            extra = sorted(set(records) - expected_ids)
            raise ConsolidationError(
                f"{label} must exactly cover source samples; "
                f"missing={missing}, extra={extra}"
            )
    if not set(adjudications).issubset(expected_ids):
        raise ConsolidationError(
            "adjudication records contain sample IDs outside the source set"
        )
    for sample_id, digest in sample_hashes.items():
        if proposals[sample_id].code_sha256 != digest:
            raise ConsolidationError(
                f"teacher proposal hash does not match source for {sample_id}"
            )
        if critics[sample_id].code_sha256 != digest:
            raise ConsolidationError(
                f"critic review hash does not match source for {sample_id}"
            )
        adjudication = adjudications.get(sample_id)
        if adjudication is not None and adjudication.code_sha256 != digest:
            raise ConsolidationError(
                f"adjudication hash does not match source for {sample_id}"
            )


def _validate_prompt_freeze(
    proposals: dict[str, TeacherProposal],
    critics: dict[str, CriticReview],
    adjudications: dict[str, AdjudicationReview],
    *,
    allow_pilot_v1: bool,
) -> None:
    unexpected_proposals = sorted(
        sample_id
        for sample_id, proposal in proposals.items()
        if proposal.prompt_version != REFERENCE_PROMPT_VERSION
    )
    unexpected_critics = sorted(
        sample_id
        for sample_id, critic in critics.items()
        if critic.prompt_version != CRITIC_PROMPT_VERSION
    )
    unexpected_adjudications = sorted(
        sample_id
        for sample_id, adjudication in adjudications.items()
        if adjudication.prompt_version != ADJUDICATOR_PROMPT_VERSION
    )
    if not allow_pilot_v1 and (
        unexpected_proposals or unexpected_critics or unexpected_adjudications
    ):
        raise ConsolidationError(
            "non-current prompt versions require explicit allow_pilot_v1=True; "
            f"teacher={unexpected_proposals}, critic={unexpected_critics}, "
            f"adjudicator={unexpected_adjudications}"
        )

    if allow_pilot_v1:
        mismatched: list[str] = []
        for sample_id, proposal in proposals.items():
            versions = {
                "teacher": proposal.prompt_version.rsplit("-v", maxsplit=1)[-1],
                "critic": critics[sample_id].prompt_version.rsplit("-v", maxsplit=1)[-1],
            }
            adjudication = adjudications.get(sample_id)
            if adjudication is not None:
                versions["adjudicator"] = adjudication.prompt_version.rsplit(
                    "-v", maxsplit=1
                )[-1]
            if len(set(versions.values())) != 1:
                mismatched.append(f"{sample_id}:{versions}")
        if mismatched:
            raise ConsolidationError(
                "annotation stages mix prompt generations within a sample; "
                f"mismatched={mismatched}"
            )


def consolidate_jsonl_files(
    *,
    samples_path: Path,
    proposals_path: Path,
    critics_path: Path,
    output_path: Path,
    expected_count: int,
    adjudications_path: Path | None = None,
    overwrite: bool = False,
    allow_pilot_v1: bool = False,
    teacher_actor: AnnotatorIdentity = DEFAULT_TEACHER,
    critic_actor: AnnotatorIdentity = DEFAULT_CRITIC,
    adjudicator_actor: AnnotatorIdentity = DEFAULT_ADJUDICATOR,
) -> ConsolidationSummary:
    """Validate every stage before atomically replacing the private output JSONL."""

    if output_path.exists() and not overwrite:
        raise ConsolidationError(
            f"output already exists: {output_path}; pass overwrite=True explicitly"
        )
    if expected_count < 1:
        raise ConsolidationError("expected_count must be at least 1")
    input_paths = {
        samples_path.resolve(),
        proposals_path.resolve(),
        critics_path.resolve(),
    }
    if adjudications_path is not None:
        input_paths.add(adjudications_path.resolve())
    if output_path.resolve() in input_paths:
        raise ConsolidationError("output path must differ from every input path")
    sample_hashes = _load_sample_hashes(samples_path)
    proposals = _load_jsonl_models(proposals_path, TeacherProposal)
    critics = _load_jsonl_models(critics_path, CriticReview)
    adjudications = (
        _load_jsonl_models(adjudications_path, AdjudicationReview)
        if adjudications_path is not None
        else {}
    )
    _validate_batch_coverage(
        sample_hashes=sample_hashes,
        proposals=proposals,
        critics=critics,
        adjudications=adjudications,
        expected_count=expected_count,
    )
    _validate_prompt_freeze(
        proposals,
        critics,
        adjudications,
        allow_pilot_v1=allow_pilot_v1,
    )

    references = [
        consolidate_reference(
            proposals[sample_id],
            critics[sample_id],
            adjudications.get(sample_id),
            teacher_actor=teacher_actor,
            critic_actor=critic_actor,
            adjudicator_actor=adjudicator_actor,
        )
        for sample_id in sorted(sample_hashes)
    ]
    serialized = "".join(
        json.dumps(
            reference.model_dump(mode="json"),
            ensure_ascii=False,
            separators=(",", ":"),
        )
        + "\n"
        for reference in references
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=output_path.parent,
            prefix=f".{output_path.name}.",
            suffix=".tmp",
            delete=False,
        ) as stream:
            temporary_path = Path(stream.name)
            stream.write(serialized)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_path, output_path)
    except OSError as error:
        raise ConsolidationError(f"cannot write {output_path}: {error}") from error
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()

    accepted = sum(
        record.decision == IssueDecision.ACCEPTED
        for reference in references
        for record in reference.primary_issues
    )
    rejected = sum(
        record.decision == IssueDecision.REJECTED
        for reference in references
        for record in reference.primary_issues
    )
    return ConsolidationSummary(
        sample_count=len(references),
        accepted_issue_count=accepted,
        rejected_issue_count=rejected,
        clean_sample_count=sum(
            reference.clean_status == CleanStatus.VERIFIED_CLEAN
            for reference in references
        ),
        defective_sample_count=sum(
            reference.clean_status == CleanStatus.CONTAINS_DEFECTS
            for reference in references
        ),
        adjudicated_candidate_count=sum(
            len(adjudication.decisions) for adjudication in adjudications.values()
        ),
    )
