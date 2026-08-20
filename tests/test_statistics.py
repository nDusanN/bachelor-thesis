from __future__ import annotations

from src.reviewer.evaluation import (
    holm_adjust,
    mean_pairwise_prediction_jaccard,
    paired_bootstrap_mean_difference,
    paired_wilcoxon,
)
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


def test_repeatability_jaccard_uses_structured_primary_issues_only():
    first = result()
    same = result()
    different = result(issue_type="runtime", line=3)
    assert mean_pairwise_prediction_jaccard([first, same]) == 1.0
    assert mean_pairwise_prediction_jaccard([first, different]) == 0.0
    assert mean_pairwise_prediction_jaccard([first]) is None
