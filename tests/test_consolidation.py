from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src.reviewer.annotation import (
    ConsolidationError,
    consolidate_jsonl_files,
    consolidate_reference,
)
from src.reviewer.schemas.reference import (
    AdjudicationReview,
    CriticReview,
    PrimaryIssue,
    TeacherProposal,
)


ROOT = Path(__file__).resolve().parents[1]


def _reference_data() -> dict[str, object]:
    return json.loads(
        (
            ROOT
            / "examples"
            / "reference-annotations"
            / "binary_search_buggy.json"
        ).read_text(encoding="utf-8")
    )


def _issue(
    source: PrimaryIssue,
    issue_id: str,
    *,
    severity: str | None = None,
) -> PrimaryIssue:
    data = source.model_dump(mode="json")
    data["issue_id"] = issue_id
    if severity is not None:
        data["severity"] = severity
        data["severity_rationale"] = (
            "Post-pilot operational severity rationale for this candidate."
        )
    return PrimaryIssue.model_validate(data)


def _stages() -> tuple[TeacherProposal, CriticReview, AdjudicationReview]:
    data = _reference_data()
    first = PrimaryIssue.model_validate(data["primary_issues"][0]["issue"])
    second = PrimaryIssue.model_validate(data["primary_issues"][1]["issue"])
    revised_second = _issue(second, second.issue_id, severity="medium")
    omission = _issue(first, "binary_search_buggy:PRI-003")
    proposal = TeacherProposal.model_validate(
        {
            "schema_version": "reference-annotation-v1.0.0",
            "prompt_version": "reference-proposal-v1.0.0",
            "sample_id": data["sample_id"],
            "code_sha256": data["code_sha256"],
            "specification": data["specification"],
            "eligibility": data["eligibility"],
            "proposed_clean_status": "contains_defects",
            "proposed_primary_issues": [
                first.model_dump(mode="json"),
                second.model_dump(mode="json"),
            ],
            "maintainability_findings": [],
            "completed_at": "2026-08-20T18:00:00+02:00",
        }
    )
    critic = CriticReview.model_validate(
        {
            "schema_version": "reference-annotation-v1.0.0",
            "prompt_version": "reference-critic-v1.0.0",
            "sample_id": data["sample_id"],
            "code_sha256": data["code_sha256"],
            "independent_assessment": (
                "Independent review confirms one issue, revises one, and adds one."
            ),
            "issue_reviews": [
                {
                    "issue_id": first.issue_id,
                    "recommendation": "confirm",
                    "rationale": "Independent execution confirms the proposed defect.",
                    "suggested_revision": None,
                },
                {
                    "issue_id": second.issue_id,
                    "recommendation": "revise",
                    "rationale": "The issue is valid but its severity requires revision.",
                    "suggested_revision": revised_second.model_dump(mode="json"),
                },
            ],
            "omissions": [omission.model_dump(mode="json")],
            "clean_assessment": "contains_defects",
            "completed_at": "2026-08-20T18:10:00+02:00",
        }
    )
    adjudication = AdjudicationReview.model_validate(
        {
            "schema_version": "reference-annotation-v1.0.0",
            "prompt_version": "reference-adjudicator-v1.0.0",
            "sample_id": data["sample_id"],
            "code_sha256": data["code_sha256"],
            "decisions": [
                {
                    "issue_id": second.issue_id,
                    "decision": "accepted",
                    "rationale": "The critic revision is supported by the operational rubric.",
                    "final_issue": revised_second.model_dump(mode="json"),
                }
            ],
            "completed_at": "2026-08-20T18:20:00+02:00",
        }
    )
    return proposal, critic, adjudication


def _write_jsonl(path: Path, records: list[dict[str, object]]) -> None:
    path.write_text(
        "".join(
            json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"
            for record in records
        ),
        encoding="utf-8",
    )


def test_consolidation_applies_revision_and_accepts_nondisputed_omission():
    proposal, critic, adjudication = _stages()
    reference = consolidate_reference(proposal, critic, adjudication)

    assert reference.guideline_version == "annotation-guidelines-v1.1.0"
    assert len(reference.primary_issues) == 3
    assert all(record.decision.value == "accepted" for record in reference.primary_issues)
    revised = reference.primary_issues[1]
    assert revised.issue.severity.value == "medium"
    assert [event.action.value for event in revised.history] == [
        "teacher_proposed",
        "critic_disputed",
        "adjudicator_accepted",
    ]
    omission = reference.primary_issues[2]
    assert omission.origin.value == "critic_omission"
    assert [event.action.value for event in omission.history] == [
        "critic_omission_added"
    ]
    assert (
        reference.provenance.teacher_proposal.prompt_version
        == "reference-proposal-v1.0.0"
    )


def test_consolidation_preserves_adjudicated_rejection_history():
    proposal, critic, adjudication = _stages()
    omission = critic.omissions[0]
    adjudication_data = adjudication.model_dump(mode="json")
    adjudication_data["decisions"].append(
        {
            "issue_id": omission.issue_id,
            "decision": "rejected",
            "rationale": "The candidate is not independently supported by the code.",
            "final_issue": None,
        }
    )
    reference = consolidate_reference(
        proposal,
        critic,
        AdjudicationReview.model_validate(adjudication_data),
    )

    rejected = reference.primary_issues[2]
    assert rejected.decision.value == "rejected"
    assert rejected.issue.issue_id == omission.issue_id
    assert [event.action.value for event in rejected.history] == [
        "critic_omission_added",
        "adjudicator_rejected",
    ]


def test_consolidation_fails_closed_without_required_adjudication():
    proposal, critic, _ = _stages()
    with pytest.raises(ConsolidationError, match="require adjudication"):
        consolidate_reference(proposal, critic)


def test_consolidation_rejects_missing_critic_coverage():
    proposal, critic, adjudication = _stages()
    critic_data = critic.model_dump(mode="json")
    critic_data["issue_reviews"] = critic_data["issue_reviews"][:1]
    incomplete = CriticReview.model_validate(critic_data)
    with pytest.raises(ConsolidationError, match="exactly match"):
        consolidate_reference(proposal, incomplete, adjudication)


def test_consolidation_rejects_unknown_adjudication_id():
    proposal, critic, adjudication = _stages()
    unknown = _issue(
        proposal.proposed_primary_issues[0],
        "binary_search_buggy:PRI-004",
    )
    adjudication_data = adjudication.model_dump(mode="json")
    adjudication_data["decisions"].append(
        {
            "issue_id": unknown.issue_id,
            "decision": "accepted",
            "rationale": "This decision has no corresponding critic candidate.",
            "final_issue": unknown.model_dump(mode="json"),
        }
    )
    with pytest.raises(ConsolidationError, match="neither critic"):
        consolidate_reference(
            proposal,
            critic,
            AdjudicationReview.model_validate(adjudication_data),
        )


def test_jsonl_consolidation_checks_hashes_prompts_and_writes_final_output(
    tmp_path: Path,
):
    proposal, critic, adjudication = _stages()
    code = (
        ROOT / "examples" / "python-samples" / "binary_search_buggy.py"
    ).read_text(encoding="utf-8")
    assert hashlib.sha256(code.encode("utf-8")).hexdigest() == proposal.code_sha256

    samples = tmp_path / "samples.jsonl"
    proposals = tmp_path / "proposals.jsonl"
    critics = tmp_path / "critics.jsonl"
    adjudications = tmp_path / "adjudications.jsonl"
    output = tmp_path / "references.jsonl"
    _write_jsonl(
        samples,
        [
            {
                "sample_id": proposal.sample_id,
                "code": code,
                "code_sha256": proposal.code_sha256,
            }
        ],
    )
    _write_jsonl(proposals, [proposal.model_dump(mode="json")])
    _write_jsonl(critics, [critic.model_dump(mode="json")])
    _write_jsonl(adjudications, [adjudication.model_dump(mode="json")])

    with pytest.raises(ConsolidationError, match="allow_pilot_v1"):
        consolidate_jsonl_files(
            samples_path=samples,
            proposals_path=proposals,
            critics_path=critics,
            adjudications_path=adjudications,
            output_path=output,
            expected_count=1,
        )
    assert not output.exists()

    summary = consolidate_jsonl_files(
        samples_path=samples,
        proposals_path=proposals,
        critics_path=critics,
        adjudications_path=adjudications,
        output_path=output,
        expected_count=1,
        allow_pilot_v1=True,
    )
    assert summary.sample_count == 1
    assert summary.accepted_issue_count == 3
    assert summary.rejected_issue_count == 0
    assert summary.defective_sample_count == 1
    record = json.loads(output.read_text(encoding="utf-8"))
    assert record["guideline_version"] == "annotation-guidelines-v1.1.0"
    assert (
        record["provenance"]["critic_review"]["prompt_version"]
        == "reference-critic-v1.0.0"
    )


def test_jsonl_consolidation_accepts_current_prompts_without_pilot_override(
    tmp_path: Path,
):
    proposal, critic, adjudication = _stages()
    proposal_data = proposal.model_dump(mode="json")
    proposal_data["prompt_version"] = "reference-proposal-v1.1.0"
    critic_data = critic.model_dump(mode="json")
    critic_data["prompt_version"] = "reference-critic-v1.1.0"
    adjudication_data = adjudication.model_dump(mode="json")
    adjudication_data["prompt_version"] = "reference-adjudicator-v1.1.0"
    proposal = TeacherProposal.model_validate(proposal_data)
    critic = CriticReview.model_validate(critic_data)
    adjudication = AdjudicationReview.model_validate(adjudication_data)

    code = (
        ROOT / "examples" / "python-samples" / "binary_search_buggy.py"
    ).read_text(encoding="utf-8")
    samples = tmp_path / "samples.jsonl"
    proposals = tmp_path / "proposals.jsonl"
    critics = tmp_path / "critics.jsonl"
    adjudications = tmp_path / "adjudications.jsonl"
    output = tmp_path / "references.jsonl"
    _write_jsonl(
        samples,
        [
            {
                "sample_id": proposal.sample_id,
                "code": code,
                "code_sha256": proposal.code_sha256,
            }
        ],
    )
    _write_jsonl(proposals, [proposal.model_dump(mode="json")])
    _write_jsonl(critics, [critic.model_dump(mode="json")])
    _write_jsonl(adjudications, [adjudication.model_dump(mode="json")])

    summary = consolidate_jsonl_files(
        samples_path=samples,
        proposals_path=proposals,
        critics_path=critics,
        adjudications_path=adjudications,
        output_path=output,
        expected_count=1,
    )
    assert summary.accepted_issue_count == 3


def test_pilot_override_rejects_mixed_prompt_generations(tmp_path: Path):
    proposal, critic, adjudication = _stages()
    critic_data = critic.model_dump(mode="json")
    critic_data["prompt_version"] = "reference-critic-v1.1.0"
    critic = CriticReview.model_validate(critic_data)
    code = (
        ROOT / "examples" / "python-samples" / "binary_search_buggy.py"
    ).read_text(encoding="utf-8")
    samples = tmp_path / "samples.jsonl"
    proposals = tmp_path / "proposals.jsonl"
    critics = tmp_path / "critics.jsonl"
    adjudications = tmp_path / "adjudications.jsonl"
    output = tmp_path / "references.jsonl"
    _write_jsonl(
        samples,
        [
            {
                "sample_id": proposal.sample_id,
                "code": code,
                "code_sha256": proposal.code_sha256,
            }
        ],
    )
    _write_jsonl(proposals, [proposal.model_dump(mode="json")])
    _write_jsonl(critics, [critic.model_dump(mode="json")])
    _write_jsonl(adjudications, [adjudication.model_dump(mode="json")])

    with pytest.raises(ConsolidationError, match="mix prompt generations"):
        consolidate_jsonl_files(
            samples_path=samples,
            proposals_path=proposals,
            critics_path=critics,
            adjudications_path=adjudications,
            output_path=output,
            expected_count=1,
            allow_pilot_v1=True,
        )
    assert not output.exists()


def test_jsonl_consolidation_does_not_replace_output_on_validation_failure(
    tmp_path: Path,
):
    proposal, critic, adjudication = _stages()
    samples = tmp_path / "samples.jsonl"
    proposals = tmp_path / "proposals.jsonl"
    critics = tmp_path / "critics.jsonl"
    adjudications = tmp_path / "adjudications.jsonl"
    output = tmp_path / "references.jsonl"
    _write_jsonl(
        samples,
        [
            {
                "sample_id": proposal.sample_id,
                "code": "print('different')\n",
                "code_sha256": proposal.code_sha256,
            }
        ],
    )
    _write_jsonl(proposals, [proposal.model_dump(mode="json")])
    _write_jsonl(critics, [critic.model_dump(mode="json")])
    _write_jsonl(adjudications, [adjudication.model_dump(mode="json")])
    output.write_text("sentinel\n", encoding="utf-8")

    with pytest.raises(ConsolidationError, match="does not match code"):
        consolidate_jsonl_files(
            samples_path=samples,
            proposals_path=proposals,
            critics_path=critics,
            adjudications_path=adjudications,
            output_path=output,
            expected_count=1,
            overwrite=True,
            allow_pilot_v1=True,
        )
    assert output.read_text(encoding="utf-8") == "sentinel\n"
