"""Failure-aware post-acquisition analysis over immutable experiment records."""

from __future__ import annotations

import hashlib
import json
import random
import warnings
from collections import Counter, defaultdict
from dataclasses import asdict
from pathlib import Path
from statistics import fmean, median, pstdev
from typing import Any, Iterable, Mapping, Sequence

from scipy.stats import rankdata

from .analysis import (
    _evaluation_snapshot,
    _load_match_adjudications,
    _repeatability_summary,
    _variant_bootstrap,
    _variant_summary,
)
from .config import (
    ExperimentConfig,
    ResearchQuestionView,
    load_primary_analysis_views,
    validate_primary_analysis_views,
)
from .dataset import Sample, load_samples
from .evaluation import (
    PairAdjudication,
    evaluate_run,
    holm_adjust,
    paired_bootstrap_mean_difference,
    paired_wilcoxon,
)
from .preflight import REPOSITORY_ROOT, sha256_file, sha256_path
from .result_bundle import (
    FrozenBundleSnapshot,
    LOCK_PATH,
    verify_fetched_bundle,
)
from .schemas.reference import EvaluationScope, IssueDecision
from .schemas.run import MatchAdjudicationRecord, RunManifest, RunRecord


POSTHOC_ANALYSIS_VERSION = "posthoc-failure-aware-analysis-v1.0.0"
AMBIGUITY_PACKET_VERSION = "match-ambiguity-packet-v1.0.0"
FROZEN_ANALYSIS_DEPENDENCIES = (
    "src/reviewer/analysis.py",
    "src/reviewer/evaluation/metrics.py",
    "src/reviewer/evaluation/statistics.py",
    "experiments/views/primary-matrix-views-v1.yaml",
)


def _percentile(values: Sequence[float], probability: float) -> float:
    ordered = sorted(values)
    position = probability * (len(ordered) - 1)
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower
    return ordered[lower] * (1 - fraction) + ordered[upper] * fraction


def _bootstrap_mean(
    values: Sequence[float],
    *,
    resamples: int,
    seed: int,
) -> dict[str, float | int] | None:
    if len(values) < 2:
        return None
    rng = random.Random(seed)
    draws = [
        fmean(values[rng.randrange(len(values))] for _ in values)
        for _ in range(resamples)
    ]
    return {
        "estimate": fmean(values),
        "lower": _percentile(draws, 0.025),
        "upper": _percentile(draws, 0.975),
        "confidence_level": 0.95,
        "resamples": resamples,
        "seed": seed,
    }


def _rank_biserial(values: Sequence[float]) -> float:
    nonzero = [value for value in values if value != 0]
    if not nonzero:
        return 0.0
    ranks = rankdata([abs(value) for value in nonzero], method="average")
    positive = sum(
        rank for rank, value in zip(ranks, nonzero) if value > 0
    )
    negative = sum(
        rank for rank, value in zip(ranks, nonzero) if value < 0
    )
    return float((positive - negative) / (positive + negative))


def _rank_biserial_interval(
    first: Sequence[float],
    second: Sequence[float],
    *,
    resamples: int,
    seed: int,
) -> dict[str, float | int]:
    differences = [left - right for left, right in zip(first, second)]
    rng = random.Random(seed)
    draws = [
        _rank_biserial(
            [
                differences[rng.randrange(len(differences))]
                for _ in differences
            ]
        )
        for _ in range(resamples)
    ]
    return {
        "estimate": _rank_biserial(differences),
        "lower": _percentile(draws, 0.025),
        "upper": _percentile(draws, 0.975),
        "confidence_level": 0.95,
        "resamples": resamples,
        "seed": seed,
    }


def _frozen_analysis_contract(
    fetch_root: Path,
) -> tuple[int, int, dict[str, str]]:
    bundle = fetch_root / "state/frozen-lock.bundle"
    dependency_hashes: dict[str, str] = {}
    with FrozenBundleSnapshot(bundle) as snapshot:
        lock = json.loads(snapshot.read_bytes(LOCK_PATH))
        statistics = lock.get("methodology", {}).get("statistics", {})
        bootstrap = (
            statistics.get("bootstrap")
            if isinstance(statistics, dict)
            else None
        )
        if not isinstance(bootstrap, dict):
            raise ValueError("frozen lock lacks its statistical contract")
        resamples = bootstrap.get("resamples")
        seed = bootstrap.get("seed")
        if type(resamples) is not int or type(seed) is not int:
            raise ValueError("frozen bootstrap parameters are invalid")
        for relative in FROZEN_ANALYSIS_DEPENDENCIES:
            frozen = snapshot.read_bytes(relative)
            current = REPOSITORY_ROOT / relative
            if current.read_bytes() != frozen:
                raise ValueError(
                    f"local frozen analysis dependency differs: {relative}"
                )
            dependency_hashes[relative] = hashlib.sha256(frozen).hexdigest()
    return resamples, seed, dependency_hashes


def _load_verified_samples(
    samples_path: Path,
    references_path: Path,
    manifests: Mapping[str, RunManifest],
) -> dict[str, Sample]:
    sample_sha = sha256_path(samples_path)
    reference_sha = sha256_path(references_path)
    for name, manifest in manifests.items():
        if (
            manifest.dataset.samples_artifact_sha256 != sample_sha
            or manifest.dataset.references_artifact_sha256 != reference_sha
        ):
            raise ValueError(f"{name}: analysis inputs differ from run manifest")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        samples = load_samples(
            samples_path,
            references_path,
            scopes=(
                EvaluationScope.CORE,
                EvaluationScope.CONTEXT_STRESS,
                EvaluationScope.EXCLUDED,
            ),
        )
    by_id = {sample.sample_id: sample for sample in samples}
    if len(by_id) != len(samples):
        raise ValueError("analysis samples contain duplicate identifiers")
    for name, manifest in manifests.items():
        snapshots = {sample.sample_id: sample for sample in manifest.dataset.samples}
        if set(snapshots) != set(by_id):
            raise ValueError(f"{name}: sample set differs from run manifest")
        for sample_id, sample in by_id.items():
            frozen = snapshots[sample_id]
            if (
                frozen.code_sha256 != sample.code_sha256
                or frozen.reference_sha256 != sample.reference_sha256
                or frozen.scope != sample.scope
                or frozen.length_band != sample.length_band
            ):
                raise ValueError(f"{name}: sample snapshot differs from inputs")
    return by_id


def _load_run_records(
    fetch_root: Path,
) -> tuple[
    dict[str, RunManifest],
    dict[str, list[RunRecord]],
    dict[str, list[RunRecord]],
]:
    manifests: dict[str, RunManifest] = {}
    records: dict[str, list[RunRecord]] = {}
    archived: dict[str, list[RunRecord]] = {}
    for path in sorted((fetch_root / "runs").iterdir()):
        if not path.is_dir() or not (path / "manifest.json").is_file():
            continue
        from .artifacts import RunArtifactStore

        store = RunArtifactStore(path)
        manifest = store.load_manifest()
        name = str(manifest.config["name"])
        manifests[name] = manifest
        records[name] = store.ordered_records(manifest)
        archived[name] = store.archived_failed_records()
    return manifests, records, archived


def _evaluate_without_source_warnings(*args: Any, **kwargs: Any):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        return evaluate_run(*args, **kwargs)


def _finalize_completed_records(
    manifest: RunManifest,
    records: Sequence[RunRecord],
    samples: Mapping[str, Sample],
    decisions: Mapping[str, list[MatchAdjudicationRecord]],
) -> list[RunRecord]:
    completed_ids = {
        record.task.task_id
        for record in records
        if record.task.included_in_metrics and record.status == "completed"
    }
    unknown = set(decisions) - completed_ids
    if unknown:
        raise ValueError(
            "adjudications reference failed, excluded, or unknown tasks: "
            + ", ".join(sorted(unknown))
        )

    finalized: list[RunRecord] = []
    for record in records:
        if not record.task.included_in_metrics or record.status != "completed":
            finalized.append(record)
            continue
        if record.response is None or record.response.prediction is None:
            raise ValueError("completed record lacks its parsed prediction")
        sample = samples[record.task.sample_id]
        provisional = _evaluate_without_source_warnings(
            record.response.prediction,
            sample.reference,
            source_code=sample.code,
        )
        if record.evaluation != _evaluation_snapshot(provisional, record):
            raise ValueError(
                f"stored evaluation for {record.task.task_id} does not reproduce"
            )
        pair_decisions = [
            PairAdjudication(
                prediction_id=decision.prediction_id,
                reference_issue_id=decision.reference_issue_id,
                same_issue=decision.same_issue,
                adjudicator=decision.adjudicator,
                rationale=decision.rationale,
            )
            for decision in decisions.get(record.task.task_id, [])
        ]
        match = _evaluate_without_source_warnings(
            record.response.prediction,
            sample.reference,
            adjudications=pair_decisions,
            source_code=sample.code,
        )
        payload = record.model_dump(mode="json")
        payload["evaluation"] = _evaluation_snapshot(match, record).model_dump(
            mode="json"
        )
        finalized.append(RunRecord.model_validate(payload))
    return finalized


def _candidate_key(
    manifest_id: str,
    task_id: str,
    prediction_id: str,
    reference_issue_id: str,
) -> str:
    value = "\0".join(
        (manifest_id, task_id, prediction_id, reference_issue_id)
    )
    return "PAIR-" + hashlib.sha256(value.encode("utf-8")).hexdigest()[:20]


def build_ambiguity_packet(
    fetch_root: str | Path,
    *,
    expected_run_id: str,
    samples_path: str | Path,
    references_path: str | Path,
    expected_sha256sums_sha256: str | None = None,
) -> dict[str, Any]:
    """Build a private, variant-blinded packet without making decisions."""

    root = Path(fetch_root).resolve()
    verification = verify_fetched_bundle(
        root,
        expected_run_id=expected_run_id,
        expected_sha256sums_sha256=expected_sha256sums_sha256,
    )
    manifests, records_by_run, _ = _load_run_records(root)
    samples = _load_verified_samples(
        Path(samples_path),
        Path(references_path),
        manifests,
    )
    candidates: list[dict[str, Any]] = []
    by_run: Counter[str] = Counter()
    by_task: Counter[str] = Counter()
    for run_name, records in sorted(records_by_run.items()):
        manifest = manifests[run_name]
        for record in records:
            if record.status != "completed" or not record.task.included_in_metrics:
                continue
            assert record.response is not None
            assert record.response.prediction is not None
            sample = samples[record.task.sample_id]
            match = _evaluate_without_source_warnings(
                record.response.prediction,
                sample.reference,
                source_code=sample.code,
            )
            if record.evaluation != _evaluation_snapshot(match, record):
                raise ValueError(
                    f"stored evaluation for {record.task.task_id} does not reproduce"
                )
            prediction_by_id = {
                f"PRED-{index:03d}": issue
                for index, issue in enumerate(
                    record.response.prediction.issues,
                    start=1,
                )
            }
            reference_by_id = {
                issue.issue_id: issue
                for issue in sample.reference.accepted_primary_issues
            }
            for pair in match.ambiguous_pairs:
                candidates.append(
                    {
                        "candidate_key": _candidate_key(
                            manifest.manifest_id,
                            record.task.task_id,
                            pair.prediction_id,
                            pair.reference_issue_id,
                        ),
                        "manifest_id": manifest.manifest_id,
                        "task_id": record.task.task_id,
                        "sample_id": sample.sample_id,
                        "prediction_id": pair.prediction_id,
                        "reference_issue_id": pair.reference_issue_id,
                        "line_overlap": pair.line_overlap,
                        "symbol_match": pair.symbol_match,
                        "symbol_conflict": pair.symbol_conflict,
                        "prediction": prediction_by_id[
                            pair.prediction_id
                        ].model_dump(mode="json"),
                        "reference": reference_by_id[
                            pair.reference_issue_id
                        ].model_dump(mode="json"),
                    }
                )
                by_run[run_name] += 1
                by_task[record.task.task_id] += 1
    candidates.sort(key=lambda item: item["candidate_key"])
    return {
        "schema_version": AMBIGUITY_PACKET_VERSION,
        "run_id": expected_run_id,
        "canonical_identity": verification["canonical_identity"],
        "human_audit_status": "not_performed",
        "human_audit_status_scope": "frozen_reference_used_for_scoring",
        "variant_blinded": True,
        "source_code_included": False,
        "decision_schema_version": "match-adjudication-v1.0.0",
        "instructions": (
            "For each candidate, decide only whether the prediction and reference "
            "describe the same issue. Record every decision in the run-specific "
            "JSONL file; positive decisions must preserve one-to-one matching."
        ),
        "candidate_count": len(candidates),
        "task_count": len(by_task),
        "candidate_count_by_run": dict(sorted(by_run.items())),
        "candidates": candidates,
    }


def _record_f1(record: RunRecord, failed_value: float) -> float:
    if record.status == "completed":
        if record.evaluation is None or not record.evaluation.match_final:
            raise ValueError("quality analysis requires final completed evaluations")
        return record.evaluation.f1
    if record.status == "failed":
        return failed_value
    raise ValueError("included measured records must be completed or failed")


def _by_sample(records: Iterable[RunRecord]) -> dict[str, list[RunRecord]]:
    output: dict[str, list[RunRecord]] = defaultdict(list)
    for record in records:
        output[record.task.sample_id].append(record)
    return dict(output)


def _imputed_sample_score(
    records: Sequence[RunRecord],
    failed_value: float,
) -> float:
    return fmean(_record_f1(record, failed_value) for record in records)


def _availability_summary(
    records: Sequence[RunRecord],
    *,
    resamples: int,
    seed: int,
) -> dict[str, Any]:
    grouped = _by_sample(records)
    lower = [
        _imputed_sample_score(sample_records, 0.0)
        for sample_records in grouped.values()
    ]
    upper = [
        _imputed_sample_score(sample_records, 1.0)
        for sample_records in grouped.values()
    ]
    completed_values = [
        record.evaluation.f1
        for record in records
        if record.status == "completed" and record.evaluation is not None
    ]
    return {
        "eligible_sample_count": len(grouped),
        "eligible_record_count": len(records),
        "completed_record_count": sum(
            record.status == "completed" for record in records
        ),
        "failed_record_count": sum(record.status == "failed" for record in records),
        "record_success_rate": (
            sum(record.status == "completed" for record in records) / len(records)
            if records
            else 0.0
        ),
        "failure_penalized_mean_sample_f1": fmean(lower) if lower else None,
        "failure_penalized_bootstrap_ci": _bootstrap_mean(
            lower,
            resamples=resamples,
            seed=seed,
        ),
        "conditional_completed_record_mean_f1": (
            fmean(completed_values) if completed_values else None
        ),
        "mean_sample_f1_identification_bounds": {
            "lower": fmean(lower) if lower else None,
            "upper": fmean(upper) if upper else None,
            "failed_output_range": [0.0, 1.0],
        },
    }


def _operational_rows(
    manifest: RunManifest,
    records: Sequence[RunRecord],
    archived: Sequence[RunRecord],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    variants = [
        variant["name"]
        for variant in manifest.config["variants"]
        if isinstance(variant, dict)
    ]
    for variant in variants:
        current = [
            record
            for record in records
            if record.task.kind == "measured"
            and record.task.variant == variant
            and record.task.included_in_metrics
        ]
        attempts = [
            *current,
            *[
                record
                for record in archived
                if record.task.kind == "measured"
                and record.task.variant == variant
                and record.task.included_in_metrics
            ],
        ]
        responses = [
            record.response for record in attempts if record.response is not None
        ]
        latencies = [response.latency_s for response in responses]
        prompt_tokens = [response.prompt_tokens for response in responses]
        completion_tokens = [
            response.completion_tokens for response in responses
        ]
        throughputs = [
            response.completion_tokens_per_second
            for response in responses
            if response.completion_tokens_per_second is not None
        ]
        failures = Counter(
            record.failure_type or "UnknownFailure"
            for record in attempts
            if record.status == "failed"
        )
        placements = Counter(
            response.runtime_processor or "unavailable" for response in responses
        )
        rows.append(
            {
                "variant": variant,
                "model": next(
                    task.model_tag
                    for task in manifest.schedule
                    if task.variant == variant
                ),
                "scheduled_measured": sum(
                    task.kind == "measured" and task.variant == variant
                    for task in manifest.schedule
                ),
                "intentionally_excluded": sum(
                    record.status == "excluded"
                    and record.task.variant == variant
                    for record in records
                ),
                "attempt_count": len(attempts),
                "completed_count": sum(
                    record.status == "completed" for record in attempts
                ),
                "failed_count": sum(
                    record.status == "failed" for record in attempts
                ),
                "attempt_success_rate": (
                    sum(record.status == "completed" for record in attempts)
                    / len(attempts)
                    if attempts
                    else None
                ),
                "json_validity_rate": (
                    sum(response.json_valid for response in responses)
                    / len(responses)
                    if responses
                    else None
                ),
                "schema_validity_rate": (
                    sum(response.schema_valid for response in responses)
                    / len(responses)
                    if responses
                    else None
                ),
                "latency_p50_s": (
                    _percentile(latencies, 0.5) if latencies else None
                ),
                "latency_p90_s": (
                    _percentile(latencies, 0.9) if latencies else None
                ),
                "mean_prompt_tokens": (
                    fmean(prompt_tokens) if prompt_tokens else None
                ),
                "mean_completion_tokens": (
                    fmean(completion_tokens) if completion_tokens else None
                ),
                "mean_completion_tokens_per_second": (
                    fmean(throughputs) if throughputs else None
                ),
                "failure_types": dict(sorted(failures.items())),
                "runtime_placements": dict(sorted(placements.items())),
            }
        )
    return rows


def _dataset_profile(samples: Mapping[str, Sample]) -> dict[str, Any]:
    scope = Counter(sample.reference.eligibility.scope.value for sample in samples.values())
    length = Counter(
        sample.reference.eligibility.length_band.value for sample in samples.values()
    )
    complexity = Counter(
        sample.reference.eligibility.complexity_band.value
        for sample in samples.values()
    )
    years = Counter(
        sample.reference.eligibility.academic_year or "unknown"
        for sample in samples.values()
    )
    specifications = Counter(
        sample.reference.specification.availability.value
        for sample in samples.values()
    )
    clean = Counter(
        sample.reference.clean_status.value for sample in samples.values()
    )
    accepted = [
        issue
        for sample in samples.values()
        for issue in sample.reference.accepted_primary_issues
    ]
    categories = Counter(issue.category for issue in accepted)
    severities = Counter(issue.severity.value for issue in accepted)
    spec_dependencies = Counter(
        issue.spec_dependency.kind.value for issue in accepted
    )
    actions = Counter(
        event.action.value
        for sample in samples.values()
        for record in sample.reference.primary_issues
        for event in record.history
    )
    decisions = Counter(
        record.decision.value
        for sample in samples.values()
        for record in sample.reference.primary_issues
    )
    roles: dict[str, dict[str, Any]] = {}
    for role, attribute in (
        ("teacher", "teacher_proposal"),
        ("critic", "critic_review"),
        ("adjudicator", "adjudication_pass"),
    ):
        passes = [
            getattr(sample.reference.provenance, attribute)
            for sample in samples.values()
        ]
        materialized = [item for item in passes if item is not None]
        roles[role] = {
            "names": sorted({item.actor.name for item in materialized}),
            "model_identifiers": sorted(
                {
                    item.actor.model_identifier
                    for item in materialized
                    if item.actor.model_identifier is not None
                }
            ),
            "prompt_versions": sorted(
                {item.prompt_version for item in materialized}
            ),
            "completed_at_min": (
                min(item.completed_at for item in materialized).isoformat()
                if materialized
                else None
            ),
            "completed_at_max": (
                max(item.completed_at for item in materialized).isoformat()
                if materialized
                else None
            ),
            "sample_count": len(materialized),
        }
    human_audits = sum(
        sample.reference.provenance.human_audit is not None
        for sample in samples.values()
    )
    if human_audits:
        raise ValueError("frozen reference unexpectedly contains a human audit")
    issue_count_histogram = Counter(
        len(sample.reference.accepted_primary_issues)
        for sample in samples.values()
    )
    return {
        "sample_count": len(samples),
        "scope_counts": dict(sorted(scope.items())),
        "length_band_counts": dict(sorted(length.items())),
        "complexity_band_counts": dict(sorted(complexity.items())),
        "academic_year_counts": dict(sorted(years.items())),
        "specification_availability_counts": dict(
            sorted(specifications.items())
        ),
        "clean_status_counts": dict(sorted(clean.items())),
        "accepted_primary_issue_count": len(accepted),
        "accepted_issue_count_histogram": {
            str(count): sample_count
            for count, sample_count in sorted(issue_count_histogram.items())
        },
        "accepted_primary_issues_by_category": dict(sorted(categories.items())),
        "accepted_primary_issues_by_severity": dict(sorted(severities.items())),
        "accepted_primary_issues_by_spec_dependency": dict(
            sorted(spec_dependencies.items())
        ),
        "maintainability_finding_count": sum(
            len(sample.reference.maintainability_findings)
            for sample in samples.values()
        ),
        "annotation_action_counts": dict(sorted(actions.items())),
        "annotation_decision_counts": dict(sorted(decisions.items())),
        "annotation_roles": roles,
        "human_audit_status": "not_performed",
        "represented_human_audit_count": 0,
        "human_audit_status_scope": "frozen_reference_used_for_scoring",
    }


def _measurement_platform(
    manifests: Mapping[str, RunManifest],
    verification: Mapping[str, Any],
) -> dict[str, Any]:
    primary = manifests["primary_matrix"]
    runtime = primary.runtime
    models = {
        model.slot: {
            "tag": model.resolved_tag,
            "digest": model.digest,
            "quantization": model.quantization_level,
            "parameter_size": model.parameter_size,
            "size_bytes": model.size_bytes,
            "advertised_context_length": model.model_context_length,
        }
        for model in primary.models
    }
    run_reports = verification["runs"]
    return {
        "execution_environment_id": runtime.execution_environment_id,
        "cloud_provider": runtime.cloud_provider,
        "cloud_region": runtime.cloud_region,
        "cloud_vm_sku": runtime.cloud_vm_sku,
        "cloud_purchase_model": runtime.cloud_purchase_model,
        "cloud_hourly_cost_usd": runtime.cloud_hourly_cost_usd,
        "processor": runtime.processor,
        "logical_cpu_count": runtime.logical_cpu_count,
        "memory_bytes": runtime.memory_bytes,
        "accelerator": runtime.accelerator,
        "accelerator_driver_version": runtime.accelerator_driver_version,
        "accelerator_memory_total_bytes": runtime.accelerator_memory_total_bytes,
        "cuda_version": runtime.cuda_version,
        "container_image_ref": runtime.container_image_ref,
        "python_version": runtime.python_version,
        "operating_system": runtime.operating_system,
        "ollama_version": runtime.ollama_version,
        "package_versions": {
            name: version
            for name, version in runtime.package_versions.items()
            if name.lower().replace("_", "-")
            in {"pylint", "pydantic", "scipy", "pandas", "matplotlib"}
        },
        "models": models,
        "acquisition_started_at": min(
            report["started_at"] for report in run_reports.values()
        ),
        "acquisition_completed_at": max(
            report["completed_at"] for report in run_reports.values()
        ),
    }


def _comparison_payload(
    first: Sequence[float],
    second: Sequence[float],
    *,
    resamples: int,
    seed: int,
) -> dict[str, Any]:
    bootstrap = paired_bootstrap_mean_difference(
        first,
        second,
        resamples=resamples,
        seed=seed,
    )
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", UserWarning)
        test = paired_wilcoxon(first, second)
    return {
        "paired_sample_count": len(first),
        "paired_mean_f1_difference": asdict(bootstrap),
        "wilcoxon": asdict(test),
        "rank_biserial_ci": _rank_biserial_interval(
            first,
            second,
            resamples=resamples,
            seed=seed + 50_000,
        ),
        "warnings": sorted({str(item.message) for item in caught}),
    }


def _contrast_inputs(
    view: ResearchQuestionView,
    by_variant: Mapping[str, list[RunRecord]],
    *,
    complete_case: bool,
) -> list[
    tuple[
        str,
        str,
        str,
        list[float],
        list[float],
        dict[str, float],
        list[str],
    ]
]:
    grouped = {
        variant: _by_sample(by_variant.get(variant, []))
        for variant in view.variants
    }
    available = {variant: set(values) for variant, values in grouped.items()}
    if view.common_subset == "view":
        base = set.intersection(*(available[variant] for variant in view.variants))
        if complete_case:
            base = {
                sample_id
                for sample_id in base
                if all(
                    all(
                        record.status == "completed"
                        for record in grouped[variant][sample_id]
                    )
                    for variant in view.variants
                )
            }
    output = []
    for contrast in view.contrasts:
        common = (
            set(base)
            if view.common_subset == "view"
            else available[contrast.first] & available[contrast.second]
        )
        if complete_case and view.common_subset == "contrast":
            common = {
                sample_id
                for sample_id in common
                if all(
                    record.status == "completed"
                    for record in (
                        *grouped[contrast.first][sample_id],
                        *grouped[contrast.second][sample_id],
                    )
                )
            }
        ordered = sorted(common)
        if len(ordered) < 2:
            continue
        if complete_case:
            first = [
                _imputed_sample_score(grouped[contrast.first][sample_id], 0.0)
                for sample_id in ordered
            ]
            second = [
                _imputed_sample_score(grouped[contrast.second][sample_id], 0.0)
                for sample_id in ordered
            ]
        else:
            first = [
                _imputed_sample_score(grouped[contrast.first][sample_id], 0.0)
                for sample_id in ordered
            ]
            second = [
                _imputed_sample_score(grouped[contrast.second][sample_id], 0.0)
                for sample_id in ordered
            ]
        lower = fmean(
            _imputed_sample_score(grouped[contrast.first][sample_id], 0.0)
            - _imputed_sample_score(grouped[contrast.second][sample_id], 1.0)
            for sample_id in ordered
        )
        upper = fmean(
            _imputed_sample_score(grouped[contrast.first][sample_id], 1.0)
            - _imputed_sample_score(grouped[contrast.second][sample_id], 0.0)
            for sample_id in ordered
        )
        output.append(
            (
                contrast.name,
                contrast.first,
                contrast.second,
                first,
                second,
                {
                    "lower": lower,
                    "upper": upper,
                },
                ordered,
            )
        )
    return output


def _analysis_views(
    manifest: RunManifest,
    records: Sequence[RunRecord],
    *,
    resamples: int,
    seed: int,
) -> dict[str, Any]:
    included = [
        record for record in records if record.task.included_in_metrics
    ]
    by_variant: dict[str, list[RunRecord]] = defaultdict(list)
    for record in included:
        by_variant[record.task.variant].append(record)
    if manifest.config["research_question"] == "PRIMARY":
        views_path = manifest.config.get("analysis_views_path")
        if not isinstance(views_path, str):
            raise ValueError("PRIMARY manifest lacks analysis_views_path")
        views = load_primary_analysis_views(REPOSITORY_ROOT / views_path)
        validate_primary_analysis_views(
            ExperimentConfig.model_validate(manifest.config),
            views,
        )
        named_views = views.views
        apply_holm = True
    elif manifest.config["research_question"] == "ABLATION":
        by_preprocess = {
            variant["preprocess"]: variant["name"]
            for variant in manifest.config["variants"]
        }
        named_views = {
            "ABLATION": ResearchQuestionView(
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
        }
        apply_holm = False
    else:
        return {}

    complete_rows: list[dict[str, Any]] = []
    penalized_rows: list[dict[str, Any]] = []
    interval_cache: dict[tuple[str, str, tuple[str, ...]], dict[str, Any]] = {}
    for view_index, (view_name, view) in enumerate(sorted(named_views.items())):
        for index, (
            name,
            first_name,
            second_name,
            first,
            second,
            bounds,
            ordered,
        ) in enumerate(
            _contrast_inputs(view, by_variant, complete_case=True)
        ):
            common = set(ordered)
            first_records = [
                record
                for record in by_variant[first_name]
                if record.task.sample_id in common
            ]
            second_records = [
                record
                for record in by_variant[second_name]
                if record.task.sample_id in common
            ]
            first_key = (view_name, first_name, tuple(ordered))
            second_key = (view_name, second_name, tuple(ordered))
            for key, variant_name, variant_records in (
                (first_key, first_name, first_records),
                (second_key, second_name, second_records),
            ):
                if key not in interval_cache:
                    interval_cache[key] = _variant_bootstrap(
                        variant_name,
                        variant_records,
                        resamples=resamples,
                        seed=seed + 30_000 + len(interval_cache),
                    )
            complete_rows.append(
                {
                    "research_question": view_name,
                    "name": name,
                    "first": first_name,
                    "second": second_name,
                    "analysis_population": "joint_valid_output_complete_case",
                    "first_summary": asdict(
                        _variant_summary(first_name, first_records)
                    ),
                    "second_summary": asdict(
                        _variant_summary(second_name, second_records)
                    ),
                    "first_bootstrap_intervals": interval_cache[first_key],
                    "second_bootstrap_intervals": interval_cache[second_key],
                    "statistics": _comparison_payload(
                        first,
                        second,
                        resamples=resamples,
                        seed=seed + view_index * 100 + index,
                    ),
                }
            )
        for index, (
            name,
            first_name,
            second_name,
            first,
            second,
            bounds,
            ordered,
        ) in enumerate(
            _contrast_inputs(view, by_variant, complete_case=False)
        ):
            penalized_rows.append(
                {
                    "research_question": view_name,
                    "name": name,
                    "first": first_name,
                    "second": second_name,
                    "analysis_population": "scheduled_eligible_failure_as_zero",
                    "first_failure_penalized_mean_sample_f1": fmean(first),
                    "second_failure_penalized_mean_sample_f1": fmean(second),
                    "statistics": _comparison_payload(
                        first,
                        second,
                        resamples=resamples,
                        seed=seed + 10_000 + view_index * 100 + index,
                    ),
                    "paired_difference_identification_bounds": bounds,
                }
            )

    for rows, family_name in (
        (complete_rows, "complete_case_nine_contrasts"),
        (penalized_rows, "failure_penalized_nine_contrasts"),
    ):
        adjusted = (
            holm_adjust(
                [row["statistics"]["wilcoxon"]["p_value"] for row in rows]
            )
            if apply_holm
            else [None] * len(rows)
        )
        for row, value in zip(rows, adjusted):
            row["statistics"]["holm_adjusted_p_value"] = value
            row["statistics"]["holm_family"] = (
                family_name if apply_holm else None
            )
            row["statistics"]["holm_family_size"] = (
                len(rows) if apply_holm else 0
            )
    return {
        "complete_case": complete_rows,
        "failure_penalized": penalized_rows,
        "confirmatory_status": (
            "post_acquisition_protocol_deviation_due_to_model_output_failures"
        ),
    }


def _stability_summary(records: Sequence[RunRecord]) -> list[dict[str, Any]]:
    completed_by_variant: dict[str, list[RunRecord]] = defaultdict(list)
    all_by_variant: dict[str, list[RunRecord]] = defaultdict(list)
    for record in records:
        if not record.task.included_in_metrics:
            continue
        all_by_variant[record.task.variant].append(record)
        if record.status == "completed":
            completed_by_variant[record.task.variant].append(record)
    conditional = {
        row["variant"]: row
        for row in _repeatability_summary(dict(completed_by_variant))
    }
    output = []
    for variant, variant_records in sorted(all_by_variant.items()):
        by_sample = _by_sample(variant_records)
        valid_issue_counts = [
            len(record.response.prediction.issues)
            for record in variant_records
            if record.status == "completed"
            and record.response is not None
            and record.response.prediction is not None
        ]
        output.append(
            {
                **conditional.get(
                    variant,
                    {
                        "variant": variant,
                        "repeated_sample_count": 0,
                        "mean_pairwise_prediction_jaccard": None,
                        "mean_primary_issue_count_stddev": None,
                    },
                ),
                "eligible_sample_count": len(by_sample),
                "scheduled_repetition_count": len(variant_records),
                "valid_repetition_count": sum(
                    record.status == "completed" for record in variant_records
                ),
                "failed_repetition_count": sum(
                    record.status == "failed" for record in variant_records
                ),
                "valid_issue_count_range": (
                    [min(valid_issue_counts), max(valid_issue_counts)]
                    if valid_issue_counts
                    else None
                ),
                "interpretation": "conditional_on_valid_structured_outputs",
            }
        )
    return output


def analyze_fetched_results(
    fetch_root: str | Path,
    *,
    expected_run_id: str,
    samples_path: str | Path,
    references_path: str | Path,
    adjudications_dir: str | Path | None = None,
    expected_sha256sums_sha256: str | None = None,
) -> dict[str, Any]:
    """Analyze valid records and preserved failures without rewriting either."""

    root = Path(fetch_root).resolve()
    verification = verify_fetched_bundle(
        root,
        expected_run_id=expected_run_id,
        expected_sha256sums_sha256=expected_sha256sums_sha256,
    )
    resamples, seed, dependency_hashes = _frozen_analysis_contract(root)
    manifests, records_by_run, archived_by_run = _load_run_records(root)
    samples = _load_verified_samples(
        Path(samples_path),
        Path(references_path),
        manifests,
    )
    decisions_root = (
        Path(adjudications_dir).resolve()
        if adjudications_dir is not None
        else None
    )

    run_outputs: dict[str, Any] = {}
    adjudication_hashes: dict[str, str | None] = {}
    for run_index, (run_name, manifest) in enumerate(sorted(manifests.items())):
        decision_path = (
            decisions_root / f"{run_name}.jsonl"
            if decisions_root is not None
            and (decisions_root / f"{run_name}.jsonl").is_file()
            else None
        )
        decisions, decision_sha = _load_match_adjudications(
            decision_path,
            manifest,
        )
        adjudication_hashes[run_name] = decision_sha
        finalized = _finalize_completed_records(
            manifest,
            records_by_run[run_name],
            samples,
            decisions,
        )
        completed = [
            record
            for record in finalized
            if record.task.included_in_metrics and record.status == "completed"
        ]
        unresolved = sum(
            len(record.evaluation.ambiguous_candidate_pairs)
            for record in completed
            if record.evaluation is not None
        )
        if unresolved:
            raise ValueError(
                f"{run_name}: {unresolved} candidate pairs remain unresolved"
            )
        included = [
            record for record in finalized if record.task.included_in_metrics
        ]
        by_variant: dict[str, list[RunRecord]] = defaultdict(list)
        attempts_by_variant: dict[str, list[RunRecord]] = defaultdict(list)
        for record in included:
            attempts_by_variant[record.task.variant].append(record)
            if record.status == "completed":
                by_variant[record.task.variant].append(record)
        for record in archived_by_run[run_name]:
            if record.task.included_in_metrics:
                attempts_by_variant[record.task.variant].append(record)

        conditional_summaries = []
        conditional_intervals: dict[str, Any] = {}
        availability: dict[str, Any] = {}
        for variant_index, variant in enumerate(
            sorted(attempts_by_variant)
        ):
            valid = by_variant.get(variant, [])
            attempts = attempts_by_variant[variant]
            if valid:
                conditional_summaries.append(
                    asdict(
                        _variant_summary(
                            variant,
                            valid,
                            operational_attempts=attempts,
                        )
                    )
                )
                if len({record.task.sample_id for record in valid}) >= 2:
                    conditional_intervals[variant] = _variant_bootstrap(
                        variant,
                        valid,
                        resamples=resamples,
                        seed=seed + run_index * 100 + variant_index,
                    )
            current_attempts = [
                record
                for record in included
                if record.task.variant == variant
            ]
            availability[variant] = _availability_summary(
                current_attempts,
                resamples=resamples,
                seed=seed + 20_000 + run_index * 100 + variant_index,
            )

        run_outputs[run_name] = {
            "manifest_id": manifest.manifest_id,
            "research_question": manifest.config["research_question"],
            "conditional_valid_output_quality": {
                "population": "valid_completed_outputs_only",
                "variant_summaries": conditional_summaries,
                "variant_bootstrap_intervals": conditional_intervals,
            },
            "availability_adjusted_quality": {
                "population": "all_scheduled_eligible_outputs",
                "failed_output_assignment": 0.0,
                "variant_summaries": availability,
            },
            "contrasts": _analysis_views(
                manifest,
                finalized,
                resamples=resamples,
                seed=seed + run_index * 1_000,
            ),
            "operational": _operational_rows(
                manifest,
                finalized,
                archived_by_run[run_name],
            ),
            "stability": (
                _stability_summary(finalized)
                if manifest.config["research_question"] == "STABILITY"
                else []
            ),
            "adjudications": {
                "path": (
                    decision_path.name if decision_path is not None else None
                ),
                "sha256": decision_sha,
                "decision_count": sum(
                    len(values) for values in decisions.values()
                ),
            },
        }

    return {
        "schema_version": POSTHOC_ANALYSIS_VERSION,
        "run_id": expected_run_id,
        "canonical_identity": verification["canonical_identity"],
        "verification": {
            "seal": verification["seal"],
            "runtime": verification["runtime"],
            "token_census": verification["token_census"],
        },
        "provenance": {
            "analysis_implementation_sha256": sha256_file(Path(__file__)),
            "frozen_dependency_sha256": dependency_hashes,
            "adjudication_sha256_by_run": adjudication_hashes,
            "bootstrap_resamples": resamples,
            "bootstrap_seed": seed,
        },
        "analysis_policy": {
            "frozen_final_analysis_status": (
                "blocked_by_preserved_model_output_failures"
            ),
            "post_acquisition_deviation": True,
            "conditional_quality_population": "valid_completed_outputs_only",
            "end_to_end_population": "all_scheduled_eligible_outputs",
            "failed_output_quality_value": 0.0,
            "failed_outputs_coerced_to_success": False,
            "automatic_retries_performed": False,
            "complete_case_missingness_assumption": (
                "not_assumed_random; conditional estimates may be biased"
            ),
            "human_audit_status": "not_performed",
            "human_audit_status_scope": "frozen_reference_used_for_scoring",
        },
        "measurement_platform": _measurement_platform(
            manifests,
            verification,
        ),
        "dataset_profile": _dataset_profile(samples),
        "runs": run_outputs,
    }
