from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.reviewer.evaluation import (
    PairAdjudication,
    aggregate_results,
    bootstrap_aggregate_metrics,
    evaluate_run,
)
from src.reviewer.schemas import ReviewResult
from src.reviewer.schemas.reference import ReferenceAnnotation


ROOT = Path(__file__).resolve().parents[1]


def load_reference(name: str) -> ReferenceAnnotation:
    path = ROOT / "examples" / "reference-annotations" / f"{name}.json"
    return ReferenceAnnotation.model_validate(json.loads(path.read_text()))


def binary_prediction() -> ReviewResult:
    return ReviewResult.model_validate(
        {
            "schema_version": "review-prediction-v1.0.0",
            "issues": [
                {
                    "issue_type": "runtime",
                    "severity": "high",
                    "line_start": 3,
                    "line_end": 3,
                    "description": "Upper bound exceeds the valid list index.",
                    "evidence": "The code initializes high to len(arr), which is out of range.",
                    "trigger": "The target is greater than the largest element.",
                    "suggestion": "Initialize high to len(arr) - 1.",
                },
                {
                    "issue_type": "runtime",
                    "severity": "high",
                    "line_start": 9,
                    "line_end": 9,
                    "description": "The lower bound can stop advancing.",
                    "evidence": "Assigning low = mid repeats when low and mid are equal.",
                    "trigger": "The target is larger than arr[mid].",
                    "suggestion": "Assign low = mid + 1.",
                },
            ],
            "quality_findings": [
                {
                    "finding_type": "excessive_length",
                    "line_start": 1,
                    "line_end": 16,
                    "description": "Synthetic non-scored quality finding.",
                    "evidence": "This finding exists only to prove evaluator separation.",
                    "suggestion": "Do not count this as a primary issue.",
                }
            ],
        }
    )


def test_perfect_primary_match_ignores_quality_findings():
    reference = load_reference("binary_search_buggy")
    code = (
        ROOT / "examples" / "python-samples" / "binary_search_buggy.py"
    ).read_text()
    result = evaluate_run(binary_prediction(), reference, source_code=code)
    assert (result.tp, result.fp, result.fn) == (2, 0, 0)
    assert result.f1 == 1.0
    assert result.severity_accuracy == 1.0
    assert result.localization_accuracy == 1.0
    assert result.is_final


def test_category_mismatch_is_not_a_match():
    data = binary_prediction().model_dump(mode="json")
    data["issues"][0]["issue_type"] = "correctness"
    data["issues"] = data["issues"][:1]
    prediction = ReviewResult.model_validate(data)
    reference_data = load_reference("binary_search_buggy").model_dump(mode="json")
    reference_data["primary_issues"] = reference_data["primary_issues"][:1]
    reference = ReferenceAnnotation.model_validate(reference_data)

    result = evaluate_run(prediction, reference)
    assert (result.tp, result.fp, result.fn) == (0, 1, 1)


def test_many_to_many_candidates_require_recorded_adjudication():
    reference_data = load_reference("binary_search_buggy").model_dump(mode="json")
    reference_data["primary_issues"][1]["issue"]["location"] = {
        "line_start": 3,
        "line_end": 3,
        "symbol": "binary_search",
    }
    reference = ReferenceAnnotation.model_validate(reference_data)
    prediction_data = binary_prediction().model_dump(mode="json")
    prediction_data["issues"] = prediction_data["issues"][:1]
    prediction = ReviewResult.model_validate(prediction_data)

    provisional = evaluate_run(prediction, reference)
    assert provisional.tp == 0
    assert len(provisional.ambiguous_pairs) == 2
    assert not provisional.is_final

    resolved = evaluate_run(
        prediction,
        reference,
        adjudications=[
            PairAdjudication(
                prediction_id="PRED-001",
                reference_issue_id="binary_search_buggy:PRI-001",
                same_issue=True,
                adjudicator="author",
                rationale="The prediction describes the upper-bound issue.",
            ),
            PairAdjudication(
                prediction_id="PRED-001",
                reference_issue_id="binary_search_buggy:PRI-002",
                same_issue=False,
                adjudicator="author",
                rationale="It does not describe the loop-progress issue.",
            ),
        ],
    )
    assert (resolved.tp, resolved.fp, resolved.fn) == (1, 0, 1)
    assert resolved.is_final


def test_symbol_only_candidate_remains_ambiguous():
    reference_data = load_reference("binary_search_buggy").model_dump(mode="json")
    reference_data["primary_issues"] = reference_data["primary_issues"][1:]
    reference = ReferenceAnnotation.model_validate(reference_data)
    prediction_data = binary_prediction().model_dump(mode="json")
    prediction_data["issues"] = prediction_data["issues"][:1]
    prediction_data["issues"][0]["line_start"] = 4
    prediction_data["issues"][0]["line_end"] = 4
    prediction = ReviewResult.model_validate(prediction_data)
    code = (
        ROOT / "examples" / "python-samples" / "binary_search_buggy.py"
    ).read_text()

    result = evaluate_run(prediction, reference, source_code=code)
    assert len(result.ambiguous_pairs) == 1
    assert result.ambiguous_pairs[0].symbol_match
    assert not result.ambiguous_pairs[0].line_overlap
    with pytest.raises(ValueError, match="ambiguous"):
        aggregate_results([result])


def test_aggregate_metrics_include_verified_clean_false_positive_rate():
    defective = evaluate_run(
        binary_prediction(),
        load_reference("binary_search_buggy"),
        source_code=(
            ROOT / "examples" / "python-samples" / "binary_search_buggy.py"
        ).read_text(),
    )
    clean_prediction = ReviewResult.model_validate(
        {
            "schema_version": "review-prediction-v1.0.0",
            "issues": [binary_prediction().model_dump(mode="json")["issues"][0]],
            "quality_findings": [],
        }
    )
    clean = evaluate_run(clean_prediction, load_reference("list_dedup_clean"))
    aggregate = aggregate_results([defective, clean])
    assert aggregate.tp == 2
    assert aggregate.fp == 1
    assert aggregate.fn == 0
    assert aggregate.micro_precision == 2 / 3
    assert aggregate.micro_recall == 1.0
    assert aggregate.macro_f1 == 0.5
    assert aggregate.clean_sample_false_positive_rate == 1.0
    assert aggregate.clean_control_count == 1
    intervals = bootstrap_aggregate_metrics(
        [defective, clean],
        resamples=1_000,
        seed=11,
    )
    assert intervals["micro_f1"].estimate == aggregate.micro_f1
    assert intervals["macro_f1"].lower <= intervals["macro_f1"].upper
