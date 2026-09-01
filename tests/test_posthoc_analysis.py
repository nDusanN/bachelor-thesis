from __future__ import annotations

from types import SimpleNamespace

from src.reviewer.config import ResearchQuestionView
from src.reviewer.posthoc_analysis import (
    _availability_summary,
    _contrast_inputs,
    _rank_biserial,
)


def record(
    sample_id: str,
    variant: str,
    *,
    f1: float | None,
):
    return SimpleNamespace(
        status="completed" if f1 is not None else "failed",
        evaluation=(
            SimpleNamespace(f1=f1, match_final=True) if f1 is not None else None
        ),
        task=SimpleNamespace(
            sample_id=sample_id,
            variant=variant,
            included_in_metrics=True,
        ),
    )


def test_failure_penalized_summary_does_not_drop_failed_outputs():
    records = [
        record("one", "first", f1=0.8),
        record("two", "first", f1=None),
    ]
    summary = _availability_summary(records, resamples=1_000, seed=4)
    assert summary["conditional_completed_record_mean_f1"] == 0.8
    assert summary["failure_penalized_mean_sample_f1"] == 0.4
    assert summary["mean_sample_f1_identification_bounds"] == {
        "lower": 0.4,
        "upper": 0.9,
        "failed_output_range": [0.0, 1.0],
    }


def test_paired_identification_bounds_use_opposite_corner_assignments():
    view = ResearchQuestionView.model_validate(
        {
            "common_subset": "contrast",
            "variants": ["first", "second"],
            "contrasts": [
                {
                    "name": "first_vs_second",
                    "first": "first",
                    "second": "second",
                }
            ],
        }
    )
    rows = _contrast_inputs(
        view,
        {
            "first": [
                record("one", "first", f1=0.8),
                record("two", "first", f1=None),
            ],
            "second": [
                record("one", "second", f1=0.2),
                record("two", "second", f1=0.4),
            ],
        },
        complete_case=False,
    )
    _, _, _, first, second, bounds, sample_ids = rows[0]
    assert sample_ids == ["one", "two"]
    assert first == [0.8, 0.0]
    assert second == [0.2, 0.4]
    assert abs(bounds["lower"] - 0.1) < 1e-12
    assert abs(bounds["upper"] - 0.6) < 1e-12


def test_rank_biserial_handles_direction_and_all_ties():
    assert _rank_biserial([1.0, 2.0, 3.0]) == 1.0
    assert _rank_biserial([-1.0, -2.0, -3.0]) == -1.0
    assert _rank_biserial([0.0, 0.0]) == 0.0
