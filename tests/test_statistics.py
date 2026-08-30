from __future__ import annotations

from src.reviewer.evaluation import (
    holm_adjust,
    mean_pairwise_prediction_jaccard,
    paired_bootstrap_mean_difference,
    paired_wilcoxon,
    planned_paired_comparisons,
    summarize_operational_runs,
)
from src.reviewer.reviewer import ReviewRun
from src.reviewer.schemas import ReviewResult


def result(issue_type: str = "correctness", line: int = 1) -> ReviewResult:
    return ReviewResult.model_validate(
        {
            "schema_version": "review-prediction-v1.0.0",
            "issues": [
                {
                    "issue_type": issue_type,
                    "severity": "high",
                    "line_start": line,
                    "line_end": line,
                    "description": "A deterministic primary issue.",
                    "evidence": "This evidence is long enough for schema validation.",
                    "trigger": None,
                    "suggestion": "Apply the deterministic correction.",
                }
            ],
            "quality_findings": [],
        }
    )


def test_paired_bootstrap_is_seeded_and_estimates_mean_difference():
    interval = paired_bootstrap_mean_difference(
        [1.0, 0.8, 0.6, 0.4],
        [0.5, 0.5, 0.5, 0.5],
        resamples=2_000,
        seed=7,
    )
    assert interval.estimate == 0.2
    assert interval.lower <= interval.estimate <= interval.upper


def test_wilcoxon_reports_rank_biserial_effect_and_zero_case():
    positive = paired_wilcoxon([1, 2, 3, 4], [0, 0, 0, 0])
    assert positive.matched_pairs_rank_biserial == 1.0
    assert positive.nonzero_pairs == 4

    equal = paired_wilcoxon([1, 2, 3], [1, 2, 3])
    assert equal.p_value == 1.0
    assert equal.matched_pairs_rank_biserial == 0.0


def test_holm_adjust_preserves_original_order():
    assert holm_adjust([0.01, 0.04, 0.03]) == [0.03, 0.06, 0.06]


def test_planned_comparisons_apply_one_holm_family():
    comparisons = planned_paired_comparisons(
        {
            "first": ([1.0, 0.8, 0.9], [0.1, 0.2, 0.3]),
            "second": ([0.5, 0.5, 0.5], [0.4, 0.3, 0.2]),
        },
        resamples=1_000,
        seed=9,
    )
    assert [comparison.name for comparison in comparisons] == ["first", "second"]
    assert all(
        comparison.holm_adjusted_p_value >= comparison.wilcoxon.p_value
        for comparison in comparisons
    )


def test_repeatability_jaccard_uses_structured_primary_issues_only():
    first = result()
    same = result()
    different = result(issue_type="runtime", line=3)
    assert mean_pairwise_prediction_jaccard([first, same]) == 1.0
    assert mean_pairwise_prediction_jaccard([first, different]) == 0.0
    assert mean_pairwise_prediction_jaccard([first]) is None


def test_operational_summary_reports_issue_count_variation():
    runs = [
        ReviewRun(
            result=result(),
            raw_output="{}",
            json_valid=True,
            schema_valid=True,
            latency_s=1.0,
            prompt_tokens=10,
            completion_tokens=5,
            completion_tokens_per_second=5.0,
        ),
        ReviewRun(
            result=ReviewResult.model_validate(
                {
                    "schema_version": "review-prediction-v1.0.0",
                    "issues": [],
                    "quality_findings": [],
                }
            ),
            raw_output="{}",
            json_valid=True,
            schema_valid=True,
            latency_s=2.0,
            prompt_tokens=10,
            completion_tokens=5,
            completion_tokens_per_second=5.0,
        ),
    ]
    summary = summarize_operational_runs(runs)
    assert summary.mean_primary_issue_count == 0.5
    assert summary.primary_issue_count_stddev == 0.5
