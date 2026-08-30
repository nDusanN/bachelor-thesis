"""Operational reliability metrics for repeated identical review runs."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
from statistics import fmean, median, pstdev
from typing import Iterable, Sequence

from ..reviewer import ReviewRun
from ..schemas import ReviewResult


PredictionSignature = tuple[str, str, int, int]


@dataclass(frozen=True)
class OperationalMetrics:
    run_count: int
    json_validity_rate: float
    schema_validity_rate: float
    median_latency_s: float
    mean_completion_tokens_per_second: float | None
    repeatability_jaccard: float | None
    mean_primary_issue_count: float
    primary_issue_count_stddev: float


def primary_prediction_signature(result: ReviewResult) -> set[PredictionSignature]:
    """Normalize primary issues only; quality findings are deliberately excluded."""

    return {
        (
            issue.issue_type.value,
            issue.severity.value,
            issue.line_start,
            issue.line_end,
        )
        for issue in result.issues
    }


def mean_pairwise_prediction_jaccard(
    results: Sequence[ReviewResult],
) -> float | None:
    if len(results) < 2:
        return None
    similarities: list[float] = []
    for first, second in combinations(results, 2):
        left = primary_prediction_signature(first)
        right = primary_prediction_signature(second)
        union = left | right
        similarities.append(len(left & right) / len(union) if union else 1.0)
    return fmean(similarities)


def summarize_operational_runs(runs: Iterable[ReviewRun]) -> OperationalMetrics:
    materialized = list(runs)
    if not materialized:
        raise ValueError("at least one run is required")
    valid_results = [
        run.result for run in materialized if run.is_valid and run.result is not None
    ]
    throughputs = [
        run.completion_tokens_per_second
        for run in materialized
        if run.completion_tokens_per_second is not None
    ]
    issue_counts = [
        len(run.result.issues) if run.result is not None else 0
        for run in materialized
    ]
    return OperationalMetrics(
        run_count=len(materialized),
        json_validity_rate=sum(run.json_valid for run in materialized)
        / len(materialized),
        schema_validity_rate=sum(run.schema_valid for run in materialized)
        / len(materialized),
        median_latency_s=median(run.latency_s for run in materialized),
        mean_completion_tokens_per_second=(
            fmean(throughputs) if throughputs else None
        ),
        repeatability_jaccard=mean_pairwise_prediction_jaccard(valid_results),
        mean_primary_issue_count=fmean(issue_counts),
        primary_issue_count_stddev=pstdev(issue_counts),
    )
