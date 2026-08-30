"""Deterministic issue matching and primary benchmark metrics."""

from __future__ import annotations

import ast
from collections import Counter
from dataclasses import dataclass
from enum import Enum
from statistics import fmean
from typing import Iterable, Sequence

from ..schemas import IssueCategory, ReviewIssue, ReviewResult
from ..schemas.reference import (
    CleanStatus,
    EvaluationScope,
    PrimaryIssue,
    ReferenceAnnotation,
)


CATEGORY_ALIASES = {
    "correctness": IssueCategory.CORRECTNESS.value,
    "runtime": IssueCategory.RUNTIME.value,
    "reliability": IssueCategory.RUNTIME.value,
    "runtime_reliability": IssueCategory.RUNTIME.value,
    "performance": IssueCategory.PERFORMANCE.value,
    "security": IssueCategory.SECURITY.value,
}


def normalize_category(category: IssueCategory | str) -> str:
    value = category.value if isinstance(category, IssueCategory) else category
    normalized = value.strip().casefold().replace("-", "_").replace("/", "_")
    normalized = "_".join(normalized.split())
    return CATEGORY_ALIASES.get(normalized, normalized)


def normalize_symbol(symbol: str | None) -> str | None:
    if symbol is None:
        return None
    normalized = symbol.strip().strip("`").replace(" ", "")
    if normalized.endswith("()"):
        normalized = normalized[:-2]
    for prefix in ("self.", "cls."):
        if normalized.startswith(prefix):
            normalized = normalized[len(prefix) :]
    return normalized or None


def _symbols_equivalent(first: str, second: str) -> bool:
    return (
        first == second
        or first.endswith(f".{second}")
        or second.endswith(f".{first}")
    )


def _lines_overlap(prediction: ReviewIssue, reference: PrimaryIssue) -> bool:
    ref = reference.location
    return not (
        prediction.line_end < ref.line_start
        or prediction.line_start > ref.line_end
    )


def _prediction_symbols(
    predictions: Sequence[ReviewIssue],
    source_code: str | None,
) -> dict[str, str]:
    if source_code is None:
        return {}
    try:
        tree = ast.parse(source_code)
    except SyntaxError:
        return {}

    symbol_ranges: list[tuple[int, int, str]] = []

    def collect(nodes: Sequence[ast.stmt], prefix: str = "") -> None:
        for node in nodes:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                qualified_name = f"{prefix}.{node.name}" if prefix else node.name
                end_line = node.end_lineno or node.lineno
                symbol_ranges.append((node.lineno, end_line, qualified_name))
                collect(node.body, qualified_name)

    collect(tree.body)
    symbols: dict[str, str] = {}
    for index, prediction in enumerate(predictions, start=1):
        containing = [
            candidate
            for candidate in symbol_ranges
            if candidate[0] <= prediction.line_start <= candidate[1]
        ]
        if containing:
            _, _, symbol = min(
                containing,
                key=lambda candidate: candidate[1] - candidate[0],
            )
            symbols[f"PRED-{index:03d}"] = symbol
    return symbols


class MatchEvidence(str, Enum):
    CATEGORY_LOCATION = "category_location"
    CATEGORY_LOCATION_SYMBOL = "category_location_symbol"
    SEMANTIC_ADJUDICATION = "semantic_adjudication"


@dataclass(frozen=True)
class CandidatePair:
    prediction_id: str
    reference_issue_id: str
    line_overlap: bool
    symbol_match: bool
    symbol_conflict: bool

    @property
    def strong(self) -> bool:
        return self.line_overlap and not self.symbol_conflict


@dataclass(frozen=True)
class PairAdjudication:
    """A recorded human decision for one ambiguous deterministic candidate."""

    prediction_id: str
    reference_issue_id: str
    same_issue: bool
    adjudicator: str
    rationale: str

    def __post_init__(self) -> None:
        if not self.adjudicator.strip():
            raise ValueError("adjudicator must be recorded")
        if len(self.rationale.strip()) < 5:
            raise ValueError("adjudication rationale must be at least 5 characters")


@dataclass(frozen=True)
class IssueMatch:
    prediction_id: str
    reference_issue_id: str
    evidence: MatchEvidence
    severity_correct: bool
    line_overlap: bool
    exact_location: bool
    symbol_correct: bool | None


@dataclass(frozen=True)
class MatchResult:
    matches: tuple[IssueMatch, ...]
    ambiguous_pairs: tuple[CandidatePair, ...]
    unmatched_prediction_ids: tuple[str, ...]
    unmatched_reference_ids: tuple[str, ...]
    prediction_count: int
    reference_count: int
    verified_clean_control: bool
    scorable: bool

    @property
    def tp(self) -> int:
        return len(self.matches)

    @property
    def fp(self) -> int:
        return self.prediction_count - self.tp

    @property
    def fn(self) -> int:
        return self.reference_count - self.tp

    @property
    def precision(self) -> float:
        if self.prediction_count == 0:
            return 1.0 if self.reference_count == 0 else 0.0
        return self.tp / self.prediction_count

    @property
    def recall(self) -> float:
        if self.reference_count == 0:
            return 1.0 if self.prediction_count == 0 else 0.0
        return self.tp / self.reference_count

    @property
    def f1(self) -> float:
        if self.precision + self.recall == 0:
            return 0.0
        return 2 * self.precision * self.recall / (self.precision + self.recall)

    @property
    def severity_accuracy(self) -> float:
        return (
            sum(match.severity_correct for match in self.matches) / self.tp
            if self.tp
            else 0.0
        )

    @property
    def localization_accuracy(self) -> float:
        """Exact line-range agreement among true-positive issue matches."""

        return (
            sum(match.exact_location for match in self.matches) / self.tp
            if self.tp
            else 0.0
        )

    @property
    def requires_adjudication(self) -> bool:
        return bool(self.ambiguous_pairs)

    @property
    def is_final(self) -> bool:
        return self.scorable and not self.requires_adjudication


@dataclass(frozen=True)
class AggregateMetrics:
    sample_count: int
    tp: int
    fp: int
    fn: int
    micro_precision: float
    micro_recall: float
    micro_f1: float
    macro_precision: float
    macro_recall: float
    macro_f1: float
    severity_accuracy: float
    localization_accuracy: float
    clean_sample_false_positive_rate: float | None
    clean_control_count: int
    unresolved_candidate_pairs: int
    is_final: bool


def _candidate_pairs(
    predictions: Sequence[ReviewIssue],
    references: Sequence[PrimaryIssue],
    prediction_symbols: dict[str, str],
) -> list[CandidatePair]:
    candidates: list[CandidatePair] = []
    for prediction_index, prediction in enumerate(predictions, start=1):
        prediction_id = f"PRED-{prediction_index:03d}"
        for reference in references:
            if normalize_category(prediction.issue_type.value) != normalize_category(
                reference.category
            ):
                continue
            overlap = _lines_overlap(prediction, reference)
            pred_symbol = normalize_symbol(prediction_symbols.get(prediction_id))
            ref_symbol = normalize_symbol(reference.location.symbol)
            symbol_match = (
                pred_symbol is not None
                and ref_symbol is not None
                and _symbols_equivalent(pred_symbol, ref_symbol)
            )
            symbol_conflict = (
                pred_symbol is not None
                and ref_symbol is not None
                and not _symbols_equivalent(pred_symbol, ref_symbol)
            )
            if overlap or symbol_match:
                candidates.append(
                    CandidatePair(
                        prediction_id=prediction_id,
                        reference_issue_id=reference.issue_id,
                        line_overlap=overlap,
                        symbol_match=symbol_match,
                        symbol_conflict=symbol_conflict,
                    )
                )
    return sorted(
        candidates,
        key=lambda pair: (pair.prediction_id, pair.reference_issue_id),
    )


def _unique_strong_matches(
    candidates: Sequence[CandidatePair],
    available_predictions: set[str],
    available_references: set[str],
) -> list[CandidatePair]:
    remaining = [
        pair
        for pair in candidates
        if pair.strong
        and pair.prediction_id in available_predictions
        and pair.reference_issue_id in available_references
    ]
    selected: list[CandidatePair] = []
    while remaining:
        pred_counts = Counter(pair.prediction_id for pair in remaining)
        ref_counts = Counter(pair.reference_issue_id for pair in remaining)
        unique = [
            pair
            for pair in remaining
            if pred_counts[pair.prediction_id] == 1
            and ref_counts[pair.reference_issue_id] == 1
        ]
        if not unique:
            break
        for pair in unique:
            available_predictions.remove(pair.prediction_id)
            available_references.remove(pair.reference_issue_id)
            selected.append(pair)
        remaining = [
            pair
            for pair in remaining
            if pair.prediction_id in available_predictions
            and pair.reference_issue_id in available_references
        ]
    return selected


def _to_match(
    pair: CandidatePair,
    prediction: ReviewIssue,
    reference: PrimaryIssue,
    evidence: MatchEvidence,
    prediction_symbol: str | None,
) -> IssueMatch:
    ref_location = reference.location
    pred_symbol = normalize_symbol(prediction_symbol)
    ref_symbol = normalize_symbol(ref_location.symbol)
    symbol_correct = (
        _symbols_equivalent(pred_symbol, ref_symbol)
        if pred_symbol is not None and ref_symbol is not None
        else None
    )
    return IssueMatch(
        prediction_id=pair.prediction_id,
        reference_issue_id=reference.issue_id,
        evidence=evidence,
        severity_correct=prediction.severity == reference.severity,
        line_overlap=pair.line_overlap,
        exact_location=(
            prediction.line_start == ref_location.line_start
            and prediction.line_end == ref_location.line_end
        ),
        symbol_correct=symbol_correct,
    )


def evaluate_run(
    result: ReviewResult,
    reference: ReferenceAnnotation,
    adjudications: Iterable[PairAdjudication] = (),
    *,
    source_code: str | None = None,
) -> MatchResult:
    """Match one prediction against a frozen reference annotation.

    Unique category-plus-overlapping-location pairs are matched automatically.
    Symbol disagreement, symbol-only candidates, and many-to-many candidate
    components remain explicit until a recorded semantic adjudication is passed.
    """

    predictions = result.issues
    references = reference.accepted_primary_issues
    pred_by_id = {
        f"PRED-{index:03d}": issue
        for index, issue in enumerate(predictions, start=1)
    }
    ref_by_id = {issue.issue_id: issue for issue in references}
    prediction_symbols = _prediction_symbols(predictions, source_code)
    candidates = _candidate_pairs(predictions, references, prediction_symbols)

    available_predictions = set(pred_by_id)
    available_references = set(ref_by_id)
    automatic = _unique_strong_matches(
        candidates, available_predictions, available_references
    )

    initially_ambiguous = {
        (pair.prediction_id, pair.reference_issue_id): pair
        for pair in candidates
        if pair.prediction_id in available_predictions
        and pair.reference_issue_id in available_references
    }
    adjudication_by_pair: dict[tuple[str, str], PairAdjudication] = {}
    for adjudication in adjudications:
        key = (adjudication.prediction_id, adjudication.reference_issue_id)
        if key not in initially_ambiguous:
            raise ValueError(
                "semantic adjudication may only resolve a currently ambiguous "
                f"candidate pair: {key!r}"
            )
        if key in adjudication_by_pair:
            raise ValueError(f"duplicate adjudication for candidate pair {key!r}")
        adjudication_by_pair[key] = adjudication

    semantic_pairs: list[CandidatePair] = []
    for key, adjudication in sorted(adjudication_by_pair.items()):
        if not adjudication.same_issue:
            continue
        pair = initially_ambiguous[key]
        if (
            pair.prediction_id not in available_predictions
            or pair.reference_issue_id not in available_references
        ):
            raise ValueError("positive adjudications must preserve one-to-one matching")
        available_predictions.remove(pair.prediction_id)
        available_references.remove(pair.reference_issue_id)
        semantic_pairs.append(pair)

    unresolved_candidates = [
        pair
        for key, pair in initially_ambiguous.items()
        if key not in adjudication_by_pair
        and pair.prediction_id in available_predictions
        and pair.reference_issue_id in available_references
    ]
    after_negative_adjudication = _unique_strong_matches(
        unresolved_candidates,
        available_predictions,
        available_references,
    )
    automatic.extend(after_negative_adjudication)

    ambiguous = tuple(
        pair
        for pair in unresolved_candidates
        if pair.prediction_id in available_predictions
        and pair.reference_issue_id in available_references
    )

    matches = [
        _to_match(
            pair,
            pred_by_id[pair.prediction_id],
            ref_by_id[pair.reference_issue_id],
            (
                MatchEvidence.CATEGORY_LOCATION_SYMBOL
                if pair.symbol_match
                else MatchEvidence.CATEGORY_LOCATION
            ),
            prediction_symbols.get(pair.prediction_id),
        )
        for pair in automatic
    ]
    matches.extend(
        _to_match(
            pair,
            pred_by_id[pair.prediction_id],
            ref_by_id[pair.reference_issue_id],
            MatchEvidence.SEMANTIC_ADJUDICATION,
            prediction_symbols.get(pair.prediction_id),
        )
        for pair in semantic_pairs
    )
    matches.sort(key=lambda match: (match.prediction_id, match.reference_issue_id))

    return MatchResult(
        matches=tuple(matches),
        ambiguous_pairs=ambiguous,
        unmatched_prediction_ids=tuple(sorted(available_predictions)),
        unmatched_reference_ids=tuple(sorted(available_references)),
        prediction_count=len(predictions),
        reference_count=len(references),
        verified_clean_control=reference.clean_status == CleanStatus.VERIFIED_CLEAN,
        scorable=reference.eligibility.scope != EvaluationScope.EXCLUDED,
    )


def aggregate_results(
    results: Iterable[MatchResult],
    *,
    require_final: bool = True,
) -> AggregateMetrics:
    scorable = [result for result in results if result.scorable]
    if not scorable:
        raise ValueError("at least one scorable result is required")
    if require_final and any(not result.is_final for result in scorable):
        raise ValueError(
            "final aggregate metrics require all ambiguous candidate pairs to be resolved"
        )

    tp = sum(result.tp for result in scorable)
    fp = sum(result.fp for result in scorable)
    fn = sum(result.fn for result in scorable)

    micro_precision = tp / (tp + fp) if tp + fp else (1.0 if fn == 0 else 0.0)
    micro_recall = tp / (tp + fn) if tp + fn else (1.0 if fp == 0 else 0.0)
    micro_f1 = (
        2 * micro_precision * micro_recall / (micro_precision + micro_recall)
        if micro_precision + micro_recall
        else 0.0
    )

    all_matches = [match for result in scorable for match in result.matches]
    match_count = len(all_matches)
    clean_controls = [result for result in scorable if result.verified_clean_control]
    clean_fpr = (
        sum(result.prediction_count > 0 for result in clean_controls)
        / len(clean_controls)
        if clean_controls
        else None
    )

    return AggregateMetrics(
        sample_count=len(scorable),
        tp=tp,
        fp=fp,
        fn=fn,
        micro_precision=micro_precision,
        micro_recall=micro_recall,
        micro_f1=micro_f1,
        macro_precision=fmean(result.precision for result in scorable),
        macro_recall=fmean(result.recall for result in scorable),
        macro_f1=fmean(result.f1 for result in scorable),
        severity_accuracy=(
            sum(match.severity_correct for match in all_matches) / match_count
            if match_count
            else 0.0
        ),
        localization_accuracy=(
            sum(match.exact_location for match in all_matches) / match_count
            if match_count
            else 0.0
        ),
        clean_sample_false_positive_rate=clean_fpr,
        clean_control_count=len(clean_controls),
        unresolved_candidate_pairs=sum(
            len(result.ambiguous_pairs) for result in scorable
        ),
        is_final=all(result.is_final for result in scorable),
    )
