"""Final-table analysis over validated durable run records."""

from __future__ import annotations

import json
import random
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from statistics import fmean, median, pstdev

from .artifacts import RunArtifactStore
from .config import (
    ExperimentConfig,
    ResearchQuestionView,
    load_primary_analysis_views,
    validate_primary_analysis_views,
)
from .dataset import load_samples
from .evaluation import (
    PairAdjudication,
    evaluate_run,
    holm_adjust,
    mean_pairwise_prediction_jaccard,
    planned_paired_comparisons,
)
from .preflight import REPOSITORY_ROOT, sha256_file, sha256_path
from .schemas.reference import EvaluationScope
from .schemas.run import (
    CandidatePairSnapshot,
    EvaluationSnapshot,
    MatchAdjudicationRecord,
    RunManifest,
    RunRecord,
)
from .token_census import ablation_census_aggregate, load_token_census


@dataclass(frozen=True)
class VariantSummary:
    variant: str
    run_count: int
    attempt_count: int
    failed_attempt_count: int
    retried_success_count: int
    attempt_success_rate: float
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
    clean_false_positive_rate: float | None
    json_validity_rate: float
    schema_validity_rate: float
    mean_latency_s: float
    median_latency_s: float
    mean_prompt_tokens: float
    mean_completion_tokens: float
    mean_completion_tokens_per_second: float | None


def _harmonic(precision: float, recall: float) -> float:
    return (
        2 * precision * recall / (precision + recall)
        if precision + recall
        else 0.0
    )


def _variant_summary(
    variant: str,
    records: list[RunRecord],
    *,
    operational_attempts: list[RunRecord] | None = None,
) -> VariantSummary:
    evaluations = [
        record.evaluation for record in records if record.evaluation is not None
    ]
    if not evaluations:
        raise ValueError(f"variant {variant} has no evaluated records")
    typed_evaluations: list[EvaluationSnapshot] = evaluations
    tp = sum(evaluation.tp for evaluation in typed_evaluations)
    fp = sum(evaluation.fp for evaluation in typed_evaluations)
    fn = sum(evaluation.fn for evaluation in typed_evaluations)
    micro_precision = tp / (tp + fp) if tp + fp else (1.0 if fn == 0 else 0.0)
    micro_recall = tp / (tp + fn) if tp + fn else (1.0 if fp == 0 else 0.0)
    matched = sum(evaluation.tp for evaluation in typed_evaluations)
    clean = [
        evaluation
        for evaluation in typed_evaluations
        if evaluation.verified_clean_control
    ]
    attempts = operational_attempts if operational_attempts is not None else records
    attempt_responses = [
        record.response for record in attempts if record.response is not None
    ]
    successful_responses = [
        record.response
        for record in records
        if record.status == "completed" and record.response is not None
    ]
    if not attempt_responses or not successful_responses:
        raise ValueError(f"variant {variant} lacks complete operational responses")
    throughputs = [
        response.completion_tokens_per_second
        for response in successful_responses
        if response.completion_tokens_per_second is not None
    ]
    return VariantSummary(
        variant=variant,
        run_count=len(records),
        attempt_count=len(attempts),
        failed_attempt_count=sum(record.status == "failed" for record in attempts),
        retried_success_count=sum(
            record.status == "completed"
            and record.response is not None
            and record.response.attempts > 1
            for record in records
        ),
        attempt_success_rate=(
            sum(record.status == "completed" for record in attempts) / len(attempts)
        ),
        sample_count=len({record.task.sample_id for record in records}),
        tp=tp,
        fp=fp,
        fn=fn,
        micro_precision=micro_precision,
        micro_recall=micro_recall,
        micro_f1=_harmonic(micro_precision, micro_recall),
        macro_precision=fmean(evaluation.precision for evaluation in typed_evaluations),
        macro_recall=fmean(evaluation.recall for evaluation in typed_evaluations),
        macro_f1=fmean(evaluation.f1 for evaluation in typed_evaluations),
        severity_accuracy=(
            sum(
                evaluation.severity_accuracy * evaluation.tp
                for evaluation in typed_evaluations
            )
            / matched
            if matched
            else 0.0
        ),
        localization_accuracy=(
            sum(
                evaluation.localization_accuracy * evaluation.tp
                for evaluation in typed_evaluations
            )
            / matched
            if matched
            else 0.0
        ),
        clean_false_positive_rate=(
            sum(evaluation.prediction_count > 0 for evaluation in clean) / len(clean)
            if clean
            else None
        ),
        json_validity_rate=sum(response.json_valid for response in attempt_responses)
        / len(attempt_responses),
        schema_validity_rate=sum(
            response.schema_valid for response in attempt_responses
        )
        / len(attempt_responses),
        mean_latency_s=fmean(
            response.latency_s for response in successful_responses
        ),
        median_latency_s=median(
            response.latency_s for response in successful_responses
        ),
        mean_prompt_tokens=fmean(
            response.prompt_tokens for response in successful_responses
        ),
        mean_completion_tokens=fmean(
            response.completion_tokens for response in successful_responses
        ),
        mean_completion_tokens_per_second=(
            fmean(throughputs) if throughputs else None
        ),
    )


def _resolve_artifact_path(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else REPOSITORY_ROOT / path


def _load_match_adjudications(
    path: Path | None,
    manifest: RunManifest,
) -> tuple[dict[str, list[MatchAdjudicationRecord]], str | None]:
    if path is None:
        return {}, None
    by_task: dict[str, list[MatchAdjudicationRecord]] = defaultdict(list)
    seen: set[tuple[str, str, str]] = set()
    with path.open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, start=1):
            if not line.strip():
                raise ValueError(f"{path}:{line_number}: blank JSONL record")
            try:
                raw = json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(f"{path}:{line_number}: invalid JSON") from error
            decision = MatchAdjudicationRecord.model_validate(raw)
            if decision.manifest_id != manifest.manifest_id:
                raise ValueError(
                    f"{path}:{line_number}: adjudication belongs to another manifest"
                )
            key = (
                decision.task_id,
                decision.prediction_id,
                decision.reference_issue_id,
            )
            if key in seen:
                raise ValueError(f"{path}:{line_number}: duplicate candidate decision")
            seen.add(key)
            by_task[decision.task_id].append(decision)
    return dict(by_task), sha256_file(path)


def _evaluation_snapshot(match, record: RunRecord) -> EvaluationSnapshot:
    assert record.response is not None and record.response.prediction is not None
    prediction = record.response.prediction
    return EvaluationSnapshot(
        match_final=match.is_final,
        ambiguous_candidate_pairs=[
            CandidatePairSnapshot(
                prediction_id=pair.prediction_id,
                reference_issue_id=pair.reference_issue_id,
                line_overlap=pair.line_overlap,
                symbol_match=pair.symbol_match,
                symbol_conflict=pair.symbol_conflict,
            )
            for pair in match.ambiguous_pairs
        ],
        tp=match.tp,
        fp=match.fp,
        fn=match.fn,
        precision=match.precision,
        recall=match.recall,
        f1=match.f1,
        severity_accuracy=match.severity_accuracy,
        localization_accuracy=match.localization_accuracy,
        prediction_count=len(prediction.issues),
        quality_finding_count=len(prediction.quality_findings),
        reference_count=match.reference_count,
        verified_clean_control=match.verified_clean_control,
    )


def _finalized_records(
    manifest: RunManifest,
    records: list[RunRecord],
    adjudications: dict[str, list[MatchAdjudicationRecord]],
) -> list[RunRecord]:
    samples_path = _resolve_artifact_path(manifest.dataset.samples_path)
    references_path = _resolve_artifact_path(manifest.dataset.references_path)
    if sha256_path(samples_path) != manifest.dataset.samples_artifact_sha256:
        raise ValueError("sample artifact no longer matches the run manifest")
    if sha256_path(references_path) != manifest.dataset.references_artifact_sha256:
        raise ValueError("reference artifact no longer matches the run manifest")
    samples = load_samples(
        samples_path,
        references_path,
        scopes=(
            EvaluationScope.CORE,
            EvaluationScope.CONTEXT_STRESS,
            EvaluationScope.EXCLUDED,
        ),
    )
    sample_by_id = {sample.sample_id: sample for sample in samples}
    known_task_ids = {
        record.task.task_id
        for record in records
        if record.task.included_in_metrics
    }
    unknown_adjudications = set(adjudications) - known_task_ids
    if unknown_adjudications:
        raise ValueError(
            "adjudications reference unknown or unscored tasks: "
            + ", ".join(sorted(unknown_adjudications))
        )

    finalized: list[RunRecord] = []
    for record in records:
        if not record.task.included_in_metrics:
            finalized.append(record)
            continue
        assert record.response is not None and record.response.prediction is not None
        sample = sample_by_id[record.task.sample_id]
        provisional = evaluate_run(
            record.response.prediction,
            sample.reference,
            source_code=sample.code,
        )
        provisional_snapshot = _evaluation_snapshot(provisional, record)
        if record.evaluation != provisional_snapshot:
            raise ValueError(
                f"stored evaluation for {record.task.task_id} does not reproduce"
            )
        decisions = [
            PairAdjudication(
                prediction_id=decision.prediction_id,
                reference_issue_id=decision.reference_issue_id,
                same_issue=decision.same_issue,
                adjudicator=decision.adjudicator,
                rationale=decision.rationale,
            )
            for decision in adjudications.get(record.task.task_id, [])
        ]
        match = evaluate_run(
            record.response.prediction,
            sample.reference,
            adjudications=decisions,
            source_code=sample.code,
        )
        payload = record.model_dump(mode="json")
        payload["evaluation"] = _evaluation_snapshot(match, record).model_dump(
            mode="json"
        )
        finalized.append(RunRecord.model_validate(payload))
    return finalized


def _percentile(sorted_values: list[float], probability: float) -> float:
    position = probability * (len(sorted_values) - 1)
    lower = int(position)
    upper = min(lower + 1, len(sorted_values) - 1)
    fraction = position - lower
    return sorted_values[lower] * (1 - fraction) + sorted_values[upper] * fraction


def _variant_bootstrap(
    variant: str,
    records: list[RunRecord],
    *,
    resamples: int,
    seed: int,
) -> dict[str, dict[str, float | int]]:
    if resamples < 1_000:
        raise ValueError("resamples must be at least 1000")
    by_sample: dict[str, list[RunRecord]] = defaultdict(list)
    for record in records:
        by_sample[record.task.sample_id].append(record)
    clusters = list(by_sample.values())
    if len(clusters) < 2:
        raise ValueError(f"variant {variant} bootstrap requires at least two samples")
    metric_names = (
        "micro_precision",
        "micro_recall",
        "micro_f1",
        "macro_precision",
        "macro_recall",
        "macro_f1",
        "severity_accuracy",
        "localization_accuracy",
    )
    estimate = _variant_summary(variant, records)
    draws = {name: [] for name in metric_names}
    rng = random.Random(seed)
    for _ in range(resamples):
        sampled = [
            record
            for _ in clusters
            for record in clusters[rng.randrange(len(clusters))]
        ]
        summary = _variant_summary(variant, sampled)
        for name in metric_names:
            draws[name].append(getattr(summary, name))
    return {
        name: {
            "estimate": getattr(estimate, name),
            "lower": _percentile(sorted(values), 0.025),
            "upper": _percentile(sorted(values), 0.975),
            "confidence_level": 0.95,
            "resamples": resamples,
            "seed": seed,
        }
        for name, values in draws.items()
    }


def _repeatability_summary(
    by_variant: dict[str, list[RunRecord]],
) -> list[dict[str, object]]:
    output: list[dict[str, object]] = []
    for variant, records in sorted(by_variant.items()):
        by_sample: dict[str, list[RunRecord]] = defaultdict(list)
        for record in records:
            by_sample[record.task.sample_id].append(record)
        repeated = [sample_records for sample_records in by_sample.values() if len(sample_records) > 1]
        jaccards: list[float] = []
        issue_count_stddevs: list[float] = []
        for sample_records in repeated:
            predictions = [
                record.response.prediction
                for record in sample_records
                if record.response is not None and record.response.prediction is not None
            ]
            similarity = mean_pairwise_prediction_jaccard(predictions)
            if similarity is not None:
                jaccards.append(similarity)
            issue_count_stddevs.append(
                pstdev(len(prediction.issues) for prediction in predictions)
            )
        output.append(
            {
                "variant": variant,
                "repeated_sample_count": len(repeated),
                "mean_pairwise_prediction_jaccard": (
                    fmean(jaccards) if jaccards else None
                ),
                "mean_primary_issue_count_stddev": (
                    fmean(issue_count_stddevs) if issue_count_stddevs else None
                ),
            }
        )
    return output


def _filter_records(
    records: list[RunRecord],
    sample_ids: set[str],
) -> list[RunRecord]:
    return [record for record in records if record.task.sample_id in sample_ids]


def _question_view(
    name: str,
    view: ResearchQuestionView,
    *,
    by_variant: dict[str, list[RunRecord]],
    attempts_by_variant: dict[str, list[RunRecord]],
    selected_sample_ids: set[str],
    resamples: int,
    seed: int,
) -> dict[str, object]:
    sample_ids_by_variant = {
        variant: {record.task.sample_id for record in by_variant[variant]}
        for variant in view.variants
    }
    if any(not sample_ids for sample_ids in sample_ids_by_variant.values()):
        raise ValueError(f"{name} has a variant with no eligible samples")
    view_common = set.intersection(*sample_ids_by_variant.values())
    contrast_vectors: dict[str, tuple[list[float], list[float]]] = {}
    contrast_metadata: dict[str, dict[str, object]] = {}

    for contrast in view.contrasts:
        common = (
            view_common
            if view.common_subset == "view"
            else sample_ids_by_variant[contrast.first]
            & sample_ids_by_variant[contrast.second]
        )
        if len(common) < 2:
            raise ValueError(
                f"{name}/{contrast.name} requires at least two common samples"
            )
        ordered_ids = sorted(common)
        first_records = _filter_records(by_variant[contrast.first], common)
        second_records = _filter_records(by_variant[contrast.second], common)
        first_f1: dict[str, list[float]] = defaultdict(list)
        second_f1: dict[str, list[float]] = defaultdict(list)
        for record in first_records:
            assert record.evaluation is not None
            first_f1[record.task.sample_id].append(record.evaluation.f1)
        for record in second_records:
            assert record.evaluation is not None
            second_f1[record.task.sample_id].append(record.evaluation.f1)
        contrast_vectors[contrast.name] = (
            [fmean(first_f1[sample_id]) for sample_id in ordered_ids],
            [fmean(second_f1[sample_id]) for sample_id in ordered_ids],
        )
        contrast_metadata[contrast.name] = {
            "name": contrast.name,
            "first": contrast.first,
            "second": contrast.second,
            "common_sample_count": len(common),
            "common_sample_ids": ordered_ids,
            "excluded_from_common_sample_ids": sorted(
                selected_sample_ids - common
            ),
            "first_summary": asdict(
                _variant_summary(
                    contrast.first,
                    first_records,
                    operational_attempts=_filter_records(
                        attempts_by_variant[contrast.first],
                        common,
                    ),
                )
            ),
            "second_summary": asdict(
                _variant_summary(
                    contrast.second,
                    second_records,
                    operational_attempts=_filter_records(
                        attempts_by_variant[contrast.second],
                        common,
                    ),
                )
            ),
        }

    comparisons = planned_paired_comparisons(
        contrast_vectors,
        resamples=resamples,
        seed=seed,
    )
    for comparison in comparisons:
        contrast_metadata[comparison.name]["statistics"] = asdict(comparison)

    summaries: list[dict[str, object]] = []
    intervals: dict[str, object] = {}
    if view.common_subset == "view":
        if len(view_common) < 2:
            raise ValueError(f"{name} requires at least two common samples")
        for index, variant in enumerate(view.variants):
            records = _filter_records(by_variant[variant], view_common)
            summaries.append(
                asdict(
                    _variant_summary(
                        variant,
                        records,
                        operational_attempts=_filter_records(
                            attempts_by_variant[variant],
                            view_common,
                        ),
                    )
                )
            )
            intervals[variant] = _variant_bootstrap(
                variant,
                records,
                resamples=resamples,
                seed=seed + index,
            )
    return {
        "research_question": name,
        "common_subset_mode": view.common_subset,
        "view_common_sample_count": (
            len(view_common) if view.common_subset == "view" else None
        ),
        "view_common_sample_ids": (
            sorted(view_common) if view.common_subset == "view" else None
        ),
        "variant_summaries": summaries,
        "variant_bootstrap_intervals": intervals,
        "contrasts": [
            contrast_metadata[contrast.name] for contrast in view.contrasts
        ],
        "holm_family_size": len(view.contrasts),
        "bootstrap_seed": seed,
    }


def _research_question_views(
    manifest: RunManifest,
    *,
    by_variant: dict[str, list[RunRecord]],
    attempts_by_variant: dict[str, list[RunRecord]],
    resamples: int,
    seed: int,
) -> dict[str, object]:
    question = manifest.config["research_question"]
    selected_ids = {
        sample.sample_id for sample in manifest.dataset.samples if sample.selected
    }
    if question == "PRIMARY":
        views_value = manifest.config.get("analysis_views_path")
        if not isinstance(views_value, str):
            raise ValueError("PRIMARY manifest lacks analysis_views_path")
        views = load_primary_analysis_views(_resolve_artifact_path(views_value))
        manifest_config = ExperimentConfig.model_validate(manifest.config)
        validate_primary_analysis_views(manifest_config, views)
        known_variants = {
            variant.name for variant in manifest_config.variants
        }
        missing_records = known_variants - set(by_variant)
        if missing_records:
            raise ValueError(
                "PRIMARY run has no included records for variants: "
                + ", ".join(sorted(missing_records))
            )
        output = {
            name: _question_view(
                name,
                view,
                by_variant=by_variant,
                attempts_by_variant=attempts_by_variant,
                selected_sample_ids=selected_ids,
                resamples=resamples,
                seed=seed + index * 100,
            )
            for index, (name, view) in enumerate(sorted(views.views.items()))
        }
        contrast_rows = [
            contrast
            for view_output in output.values()
            for contrast in view_output["contrasts"]
        ]
        adjusted = holm_adjust(
            [
                contrast["statistics"]["wilcoxon"]["p_value"]
                for contrast in contrast_rows
            ]
        )
        for contrast, adjusted_p in zip(contrast_rows, adjusted):
            contrast["statistics"]["holm_adjusted_p_value"] = adjusted_p
        for view_output in output.values():
            view_output["holm_family_size"] = len(contrast_rows)
        return output
    if question == "ABLATION":
        by_preprocess = {
            variant["preprocess"]: variant["name"]
            for variant in manifest.config["variants"]
        }
        view = ResearchQuestionView(
            common_subset="view",
            variants=[
                by_preprocess["raw"],
                by_preprocess["context_reduction"],
            ],
            contrasts=[
                {
                    "name": "context_reduction_vs_raw",
                    "first": by_preprocess["context_reduction"],
                    "second": by_preprocess["raw"],
                }
            ],
        )
        return {
            "ABLATION": _question_view(
                "ABLATION",
                view,
                by_variant=by_variant,
                attempts_by_variant=attempts_by_variant,
                selected_sample_ids=selected_ids,
                resamples=resamples,
                seed=seed,
            )
        }
    return {}


def analyze_run(
    run_dir: str | Path,
    *,
    adjudications_path: str | Path | None = None,
    resamples: int = 10_000,
    seed: int = 20260820,
) -> dict[str, object]:
    store = RunArtifactStore(run_dir)
    manifest = store.load_manifest()
    experiment_lock = None
    token_census = None
    if manifest.contracts.experiment_lock_sha256 is not None:
        from .experiment_lock import load_experiment_lock, verify_experiment_lock

        lock_value = manifest.config.get("experiment_lock_path")
        if not isinstance(lock_value, str):
            raise ValueError("manifest is missing its frozen experiment lock path")
        lock_path = _resolve_artifact_path(lock_value)
        if sha256_file(lock_path) != manifest.contracts.experiment_lock_sha256:
            raise ValueError("experiment lock differs from the run manifest")
        experiment_lock = load_experiment_lock(lock_path)
        verify_experiment_lock(experiment_lock, require_frozen=True)
        bootstrap = experiment_lock.methodology["statistics"]["bootstrap"]
        if (
            not isinstance(bootstrap, dict)
            or bootstrap.get("resamples") != resamples
            or bootstrap.get("seed") != seed
        ):
            raise ValueError(
                "analysis resamples/seed differ from the frozen experiment lock"
            )
        census_value = manifest.config.get("token_census_path")
        if not isinstance(census_value, str):
            raise ValueError("manifest is missing its frozen token census path")
        census_path = _resolve_artifact_path(census_value)
        if (
            manifest.contracts.token_census_sha256 is None
            or sha256_file(census_path)
            != manifest.contracts.token_census_sha256
        ):
            raise ValueError("token census differs from the run manifest")
        token_census = load_token_census(census_path)
    records = store.ordered_records(manifest)
    archived_failures = store.archived_failed_records()
    scheduled_ids = {task.task_id for task in manifest.schedule}
    recorded_ids = {record.task.task_id for record in records}
    if scheduled_ids != recorded_ids:
        raise ValueError("run is incomplete; every scheduled task must have a record")
    failed = [record for record in records if record.status == "failed"]
    if failed:
        raise ValueError("run contains failed tasks and cannot produce final analysis")
    included = [record for record in records if record.task.included_in_metrics]
    if not included or any(record.status != "completed" for record in included):
        raise ValueError("run has no complete measured record set")

    adjudication_path = (
        Path(adjudications_path) if adjudications_path is not None else None
    )
    decisions, adjudication_sha = _load_match_adjudications(
        adjudication_path,
        manifest,
    )
    records = _finalized_records(manifest, records, decisions)
    included = [record for record in records if record.task.included_in_metrics]
    unresolved = [
        record
        for record in included
        if record.evaluation is not None and not record.evaluation.match_final
    ]
    if unresolved:
        raise ValueError(
            "final analysis requires all ambiguous candidate pairs to be adjudicated"
        )

    by_variant: dict[str, list[RunRecord]] = defaultdict(list)
    attempts_by_variant: dict[str, list[RunRecord]] = defaultdict(list)
    for record in included:
        by_variant[record.task.variant].append(record)
        assert record.evaluation is not None
        attempts_by_variant[record.task.variant].append(record)
    manifest_task_by_id = {task.task_id: task for task in manifest.schedule}
    for archived in archived_failures:
        if archived.manifest_id != manifest.manifest_id:
            raise ValueError("archived failed attempt belongs to another manifest")
        scheduled = manifest_task_by_id.get(archived.task.task_id)
        if scheduled is None or scheduled != archived.task:
            raise ValueError("archived failed attempt is not in the manifest schedule")
        if archived.task.kind == "measured":
            attempts_by_variant[archived.task.variant].append(archived)

    question_views = _research_question_views(
        manifest,
        by_variant=by_variant,
        attempts_by_variant=attempts_by_variant,
        resamples=resamples,
        seed=seed,
    )
    variant_items = sorted(by_variant.items())
    eligibility_by_variant = {
        variant["name"]: {
            "scheduled_measured": sum(
                task.kind == "measured" and task.variant == variant["name"]
                for task in manifest.schedule
            ),
            "included_measured": sum(
                record.task.kind == "measured"
                and record.task.variant == variant["name"]
                and record.task.included_in_metrics
                for record in records
            ),
            "intentionally_excluded": sum(
                record.task.kind == "measured"
                and record.task.variant == variant["name"]
                and record.status == "excluded"
                for record in records
            ),
        }
        for variant in manifest.config["variants"]
    }
    return {
        "manifest_id": manifest.manifest_id,
        "experiment": manifest.config["name"],
        "research_question": manifest.config["research_question"],
        "adjudications": {
            "path": str(adjudication_path) if adjudication_path else None,
            "sha256": adjudication_sha,
            "decision_count": sum(len(values) for values in decisions.values()),
        },
        "variant_summaries": [
            asdict(
                _variant_summary(
                    variant,
                    variant_records,
                    operational_attempts=attempts_by_variant[variant],
                )
            )
            for variant, variant_records in variant_items
        ],
        "variant_bootstrap_intervals": {
            variant: _variant_bootstrap(
                variant,
                variant_records,
                resamples=resamples,
                seed=seed + index,
            )
            for index, (variant, variant_records) in enumerate(variant_items)
        },
        "research_question_views": question_views,
        "repeatability": _repeatability_summary(by_variant),
        "eligibility_coverage": {
            "token_census_sha256": (
                manifest.contracts.token_census_sha256
            ),
            "input_budget_tokens": (
                manifest.contracts.token_census_input_budget_tokens
            ),
            "excluded_measured_tasks": sum(
                record.status == "excluded" and record.task.kind == "measured"
                for record in records
            ),
            "by_variant": eligibility_by_variant,
            "ablation_direct_eligibility": (
                ablation_census_aggregate(token_census)
                if token_census is not None
                and manifest.config["name"] == "ablation_context_reduction"
                else None
            ),
        },
        "bootstrap_resamples": resamples,
        "bootstrap_seed": seed,
    }
