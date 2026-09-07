from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from src.reviewer.schemas import ReviewResult, to_vscode_view_model
from src.reviewer.schemas.reference import ReferenceAnnotation


ROOT = Path(__file__).resolve().parents[1]


def reference_data(name: str) -> dict[str, object]:
    path = ROOT / "examples" / "reference-annotations" / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def test_committed_reference_and_prediction_examples_validate():
    for path in sorted(
        (ROOT / "examples" / "reference-annotations").glob("*.json")
    ):
        ReferenceAnnotation.model_validate(json.loads(path.read_text(encoding="utf-8")))
    for path in sorted((ROOT / "examples" / "predictions").glob("*.json")):
        ReviewResult.model_validate(json.loads(path.read_text(encoding="utf-8")))


def test_prediction_contract_is_compact_and_has_separate_quality_findings():
    data = json.loads(
        (ROOT / "examples" / "predictions" / "primary_and_quality.json").read_text()
    )
    result = ReviewResult.model_validate(data)
    assert len(result.issues) == 1
    assert len(result.quality_findings) == 1

    with pytest.raises(ValidationError):
        ReviewResult.model_validate({**data, "final_verdict": "looks_good"})
    with pytest.raises(ValidationError):
        ReviewResult.model_validate(
            {
                "schema_version": "review-prediction-v1.0.0",
                "issues": [],
            }
        )

    invalid_type = copy.deepcopy(data)
    invalid_type["issues"][0]["issue_type"] = "edge_case"
    with pytest.raises(ValidationError):
        ReviewResult.model_validate(invalid_type)


def test_product_verdict_and_edge_notes_are_derived():
    result = ReviewResult.model_validate(
        json.loads(
            (ROOT / "examples" / "predictions" / "primary_and_quality.json").read_text()
        )
    )
    view = to_vscode_view_model(result)
    assert view.final_verdict == "primary_issues_found"
    assert view.diagnostics[0].range.start_line == 11
    assert len(view.quality_findings) == 1
    assert view.edge_case_notes == ["The collection is empty."]


def test_reference_rejects_spec_dependent_issue_without_specification():
    data = reference_data("binary_search_buggy")
    data["specification"] = {
        "availability": "unavailable",
        "summary": None,
        "source_reference": None,
        "notes": "No assignment statement was recovered.",
    }
    dependency = data["primary_issues"][0]["issue"]["spec_dependency"]
    dependency.update(
        {
            "kind": "dependent",
            "specification_reference": "Requirement 1",
        }
    )
    with pytest.raises(ValidationError, match="spec-dependent"):
        ReferenceAnnotation.model_validate(data)


def test_reference_rejects_unverified_accepted_issue():
    data = reference_data("factorial_buggy")
    data["primary_issues"][0]["issue"]["verification"]["status"] = "not_verified"
    with pytest.raises(ValidationError, match="accepted primary issues must be verified"):
        ReferenceAnnotation.model_validate(data)


def test_reference_rejects_category_subtype_mismatch():
    data = reference_data("factorial_buggy")
    data["primary_issues"][0]["issue"]["category"] = "security"
    with pytest.raises(ValidationError, match="belongs to category"):
        ReferenceAnnotation.model_validate(data)


def test_reference_rejects_duplicate_or_non_namespaced_ids():
    data = reference_data("binary_search_buggy")
    data["primary_issues"][1]["issue"]["issue_id"] = data["primary_issues"][0][
        "issue"
    ]["issue_id"]
    for event in data["primary_issues"][1]["history"]:
        event["issue_id"] = data["primary_issues"][1]["issue"]["issue_id"]
    with pytest.raises(ValidationError, match="issue_id values must be unique"):
        ReferenceAnnotation.model_validate(data)

    data = reference_data("factorial_buggy")
    data["primary_issues"][0]["issue"]["issue_id"] = "other:PRI-001"
    for event in data["primary_issues"][0]["history"]:
        event["issue_id"] = "other:PRI-001"
    with pytest.raises(ValidationError, match="namespaced by sample_id"):
        ReferenceAnnotation.model_validate(data)


def test_verified_clean_requires_no_accepted_primary_issues():
    data = reference_data("binary_search_buggy")
    data["clean_status"] = "verified_clean"
    with pytest.raises(ValidationError, match="cannot contain accepted"):
        ReferenceAnnotation.model_validate(data)


def test_reference_rejects_critic_event_before_teacher_stage():
    data = reference_data("binary_search_buggy")
    data["primary_issues"][0]["history"][1]["timestamp"] = (
        "2026-08-20T17:59:00+02:00"
    )
    with pytest.raises(ValidationError, match="chronological order"):
        ReferenceAnnotation.model_validate(data)


def test_reference_can_retain_a_versioned_adjudication_pass():
    data = reference_data("factorial_buggy")
    record = data["primary_issues"][0]
    record["history"][1]["action"] = "critic_disputed"
    record["history"].append(
        {
            "event_id": "EVT-005",
            "issue_id": record["issue"]["issue_id"],
            "action": "adjudicator_accepted",
            "actor": {
                "role": "adjudicator",
                "kind": "llm",
                "name": "Gemini",
                "model_identifier": "gemini-3.1-pro-preview",
            },
            "timestamp": "2026-08-20T18:33:00+02:00",
            "rationale": "Independent trace supports accepting the candidate.",
        }
    )
    data["provenance"]["adjudication_status"] = "completed"
    data["provenance"]["adjudication_pass"] = {
        "pass_id": "PASS-ADJUDICATOR-FACTORIAL",
        "actor": {
            "role": "adjudicator",
            "kind": "llm",
            "name": "Gemini",
            "model_identifier": "gemini-3.1-pro-preview",
        },
        "prompt_version": "reference-adjudicator-v1.1.0",
        "schema_version": "reference-annotation-v1.0.0",
        "completed_at": "2026-08-20T18:34:00+02:00",
        "output_sha256": "a" * 64,
    }
    ReferenceAnnotation.model_validate(data)
