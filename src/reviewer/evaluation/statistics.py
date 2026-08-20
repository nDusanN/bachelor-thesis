"""Paired uncertainty and significance utilities for frozen experiment outputs."""

from __future__ import annotations

import random
from dataclasses import dataclass
from statistics import fmean
from typing import Sequence

from scipy.stats import rankdata, wilcoxon


@dataclass(frozen=True)
class BootstrapInterval:
    estimate: float
    lower: float
    upper: float
    confidence_level: float
    resamples: int


@dataclass(frozen=True)
class WilcoxonResult:
    statistic: float
    p_value: float
    matched_pairs_rank_biserial: float
    nonzero_pairs: int


def _validate_pairs(first: Sequence[float], second: Sequence[float]) -> None:
    if len(first) != len(second):
        raise ValueError("paired samples must have the same length")
    if len(first) < 2:
        raise ValueError("paired comparisons require at least two samples")


def _percentile(sorted_values: Sequence[float], probability: float) -> float:
    position = probability * (len(sorted_values) - 1)
    lower_index = int(position)
    upper_index = min(lower_index + 1, len(sorted_values) - 1)
    fraction = position - lower_index
    return (
        sorted_values[lower_index] * (1 - fraction)
        + sorted_values[upper_index] * fraction
    )


def paired_bootstrap_mean_difference(
    first: Sequence[float],
    second: Sequence[float],
    *,
    confidence_level: float = 0.95,
    resamples: int = 10_000,
    seed: int = 20260820,
) -> BootstrapInterval:
    """Percentile CI for the paired mean difference ``first - second``."""

    _validate_pairs(first, second)
    if not 0.0 < confidence_level < 1.0:
        raise ValueError("confidence_level must be between 0 and 1")
    if resamples < 1_000:
        raise ValueError("resamples must be at least 1000")

    differences = [left - right for left, right in zip(first, second)]
    rng = random.Random(seed)
    bootstrap = sorted(
        fmean(differences[rng.randrange(len(differences))] for _ in differences)
        for _ in range(resamples)
    )
    alpha = 1.0 - confidence_level
    return BootstrapInterval(
        estimate=fmean(differences),
        lower=_percentile(bootstrap, alpha / 2),
        upper=_percentile(bootstrap, 1 - alpha / 2),
        confidence_level=confidence_level,
        resamples=resamples,
    )


def paired_wilcoxon(
    first: Sequence[float],
    second: Sequence[float],
) -> WilcoxonResult:
    """Two-sided paired Wilcoxon test with matched-pairs rank-biserial effect."""

    _validate_pairs(first, second)
    differences = [left - right for left, right in zip(first, second)]
    nonzero = [difference for difference in differences if difference != 0]
    if not nonzero:
        return WilcoxonResult(
            statistic=0.0,
            p_value=1.0,
            matched_pairs_rank_biserial=0.0,
            nonzero_pairs=0,
        )

    test = wilcoxon(
        first,
        second,
        alternative="two-sided",
        zero_method="wilcox",
        method="auto",
    )
    ranks = rankdata([abs(difference) for difference in nonzero], method="average")
    positive = sum(
        rank for rank, difference in zip(ranks, nonzero) if difference > 0
    )
    negative = sum(
        rank for rank, difference in zip(ranks, nonzero) if difference < 0
    )
    total = positive + negative
    return WilcoxonResult(
        statistic=float(test.statistic),
        p_value=float(test.pvalue),
        matched_pairs_rank_biserial=(positive - negative) / total,
        nonzero_pairs=len(nonzero),
    )


def holm_adjust(p_values: Sequence[float]) -> list[float]:
    """Holm step-down family-wise error correction in original input order."""

    if not p_values:
        return []
    if any(not 0.0 <= value <= 1.0 for value in p_values):
        raise ValueError("p-values must be between 0 and 1")

    ordered = sorted(enumerate(p_values), key=lambda item: item[1])
    adjusted = [0.0] * len(p_values)
    running_max = 0.0
    family_size = len(p_values)
    for rank, (original_index, p_value) in enumerate(ordered):
        candidate = min(1.0, (family_size - rank) * p_value)
        running_max = max(running_max, candidate)
        adjusted[original_index] = running_max
    return adjusted
