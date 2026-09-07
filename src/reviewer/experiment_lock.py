"""Create, finalize, and verify the pre-results experiment lock."""

from __future__ import annotations

import os
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path

from pydantic import JsonValue

from .artifacts import atomic_write_text
from .config import (
    ModelSlots,
    load_experiment_config,
    load_primary_analysis_views,
    validate_primary_analysis_views,
)
from .dataset import load_diagnostic_samples, load_samples
from .ollama_client import OllamaClient
from .preflight import (
    REPOSITORY_ROOT,
    PreflightResult,
    _selected_samples,
    git_snapshot,
    preflight_experiment,
    runtime_snapshot,
    sha256_path,
)
from .token_census import (
    EXPECTED_ABLATION_CENSUS_AGGREGATE,
    EXPECTED_PRIMARY_CENSUS_AGGREGATE,
    TOKEN_CENSUS_SCORED_CONFIG_PATHS,
    ablation_census_aggregate,
    load_token_census,
    primary_census_aggregate,
)
from .schemas.lock import ExperimentLock, LockedArtifact, LockedModel
from .schemas.reference import EvaluationScope
from .schemas.run import ModelSnapshot, RuntimeSnapshot
from .prompting.few_shot import (
    few_shot_artifact_hashes,
    few_shot_artifact_summary,
)


DEFAULT_LOCK_PATH = REPOSITORY_ROOT / "experiments" / "experiment-lock-v1.json"

STATIC_ARTIFACTS: tuple[tuple[str, str, str], ...] = (
    ("prediction_schema", "schemas/review-prediction-v1.schema.json", "model output contract"),
    ("reference_schema", "schemas/reference-annotation-v1.schema.json", "frozen reference contract"),
    ("experiment_config_schema", "schemas/experiment-config-v1.schema.json", "experiment configuration contract"),
    ("analysis_views_schema", "schemas/primary-analysis-views-v1.schema.json", "RQ view and contrast contract"),
    ("experiment_lock_schema", "schemas/experiment-lock-v1.schema.json", "pre-results freeze contract"),
    ("few_shot_exemplar_schema", "schemas/few-shot-exemplar-v1.schema.json", "compact exemplar provenance contract"),
    ("run_manifest_schema", "schemas/run-manifest-v1.schema.json", "immutable run provenance contract"),
    ("run_record_schema", "schemas/run-record-v1.schema.json", "raw and parsed output layout"),
    ("match_adjudication_schema", "schemas/match-adjudication-v1.schema.json", "ambiguous-match decision contract"),
    ("token_census_schema", "schemas/token-census-v1.schema.json", "content-free prompt token eligibility contract"),
    ("taxonomy_and_severity", "src/reviewer/schemas/common.py", "taxonomy and severity definitions"),
    ("experiment_lock_model", "src/reviewer/schemas/lock.py", "freeze validation implementation"),
    ("run_contract_model", "src/reviewer/schemas/run.py", "manifest and task validation implementation"),
    ("prediction_model", "src/reviewer/schemas/prediction.py", "prediction validation implementation"),
    ("few_shot_exemplar_model", "src/reviewer/schemas/exemplar.py", "compact exemplar validation implementation"),
    ("reference_model", "src/reviewer/schemas/reference.py", "reference validation implementation"),
    ("token_census_model", "src/reviewer/schemas/census.py", "token census validation implementation"),
    ("zero_shot_system_prompt", "prompts/system_prompt.txt", "exact evaluated system prompt"),
    ("zero_shot_builder", "src/reviewer/prompting/zero_shot.py", "exact zero-shot user prompt"),
    ("few_shot_builder", "src/reviewer/prompting/few_shot.py", "exact calibration-only few-shot prompt"),
    ("prompt_registry", "src/reviewer/prompting/__init__.py", "prompt name to implementation dispatch"),
    ("calibration_manifest", "prompts/calibration_pool/manifest.json", "frozen calibration split declaration"),
    ("configuration_model", "src/reviewer/config.py", "condition and execution validation"),
    ("dataset_loader", "src/reviewer/dataset.py", "split, hash, syntax, and reference checks"),
    ("raw_preprocessor", "src/reviewer/preprocessing/raw.py", "numbered raw source treatment"),
    ("static_preprocessor", "src/reviewer/preprocessing/static_analysis.py", "AST and pylint treatment"),
    ("static_pylint_config", "experiments/pylint-static.ini", "pinned pylint behavior"),
    ("context_reduction", "src/reviewer/preprocessing/context_reduction.py", "optional coordinate-preserving ablation"),
    ("preprocessor_registry", "src/reviewer/preprocessing/__init__.py", "preprocessor versions and metadata"),
    ("ollama_client", "src/reviewer/ollama_client.py", "transport, retry, and placement behavior"),
    ("review_runner", "src/reviewer/reviewer.py", "prompt budget and prediction validation"),
    ("batch_runner", "src/reviewer/experiment.py", "timeout, checkpoint, resume, and output behavior"),
    ("preflight", "src/reviewer/preflight.py", "dataset, model, environment, and schedule validation"),
    ("token_census_implementation", "src/reviewer/token_census.py", "model-specific prompt token census"),
    (
        "token_census_generation",
        "src/reviewer/token_census_generation.py",
        "resumable token census acquisition",
    ),
    ("token_census_cli", "scripts/token_census.py", "resumable token census command"),
    ("experiment_lock_verifier", "src/reviewer/experiment_lock.py", "freeze creation and mismatch checks"),
    ("artifact_store", "src/reviewer/artifacts.py", "atomic output persistence"),
    ("matcher_metrics", "src/reviewer/evaluation/metrics.py", "deterministic matcher and issue metrics"),
    ("evaluation_registry", "src/reviewer/evaluation/__init__.py", "evaluator export dispatch"),
    ("operational_metrics", "src/reviewer/evaluation/operational.py", "validity and repeatability metrics"),
    ("statistical_tests", "src/reviewer/evaluation/statistics.py", "bootstrap, Wilcoxon, Holm, and effect sizes"),
    ("final_analysis", "src/reviewer/analysis.py", "final table computation"),
    ("execution_estimator", "src/reviewer/estimation.py", "p50 and p90 runtime/cost estimator"),
    ("analysis_spec", "experiments/analysis-spec-v1.yaml", "predeclared tables and figures"),
    ("primary_config", "experiments/configs/primary_matrix.yaml", "deduplicated nine-condition acquisition matrix"),
    ("primary_analysis_views", "experiments/views/primary-matrix-views-v1.yaml", "RQ1/RQ2/RQ3 shared-baseline views"),
    ("stability_config", "experiments/configs/stability_subset.yaml", "repeatability subset and repetitions"),
    ("ablation_config", "experiments/configs/ablation_context_reduction.yaml", "focused context-reduction ablation"),
    ("dependencies", "requirements.txt", "pinned direct tool and runtime versions"),
    ("schema_registry", "src/reviewer/schemas/__init__.py", "runtime schema export dispatch"),
    ("evaluation_protocol", "docs/methodology/evaluation.md", "human-readable frozen evaluation protocol"),
    ("reference_protocol", "docs/methodology/reference-annotation.md", "human-readable reference construction protocol"),
    ("runpod_common", "scripts/runpod/common.sh", "shared persistent-path and safety helpers"),
    ("runpod_launcher", "scripts/runpod/launch_pod.py", "one-command Secure Cloud pod setup"),
    ("runpod_bootstrap", "scripts/runpod/bootstrap.sh", "pinned local-only Ollama runtime bootstrap"),
    ("runpod_runtime_state", "scripts/runpod/runtime_state.py", "runtime manifest and terminal markers"),
    ("runpod_transfer", "scripts/runpod/transfer.py", "allowlisted SSH transfer and return sync"),
    ("runpod_private_allowlist", "scripts/runpod/private-artifacts.txt", "exact restricted transfer boundary"),
    ("runpod_freeze", "scripts/runpod/preflight_and_freeze.sh", "model pull, smoke, and lock finalization"),
    ("runpod_freeze_recovery", "scripts/runpod/freeze_recovery.py", "interruption-safe lock and bundle recovery"),
    ("runpod_overnight", "scripts/runpod/overnight_run.sh", "detached canonical acquisition orchestration"),
    ("runpod_output_verifier", "scripts/runpod/verify_outputs.py", "manifest, record, summary, and hash verification"),
    ("runpod_stop_hook", "scripts/runpod/stop_pod.sh", "official stop API cost containment"),
    ("runpod_stop_watcher", "scripts/runpod/arm_stop_watcher.sh", "detached terminal/deadline stop watcher"),
    ("runpod_cost_deadline", "scripts/runpod/cost_deadline.py", "persistent cumulative GPU stop deadline"),
    ("runpod_gpu_attestation", "scripts/runpod/gpu_attest.sh", "pre-transfer exact GPU hard gate"),
    ("runpod_stop_supervisor", "scripts/runpod/stop_supervisor.sh", "restart supervision for the stop worker"),
    ("runpod_runbook", "docs/runpod-overnight-runbook.md", "production transfer and overnight operations"),
)

PRIVATE_ARTIFACTS: tuple[tuple[str, str, str], ...] = (
    ("benchmark", "data/dataset/raw/samples.jsonl", "exact benchmark split and order"),
    (
        "final_reference",
        "data/dataset/reference/benchmark/reference-v1.jsonl",
        "final frozen reference file",
    ),
    ("calibration_pool", "data/dataset/calibration/samples.jsonl", "disjoint calibration-only pool"),
    ("few_shot_exemplars", "data/dataset/calibration/few_shot_examples.jsonl", "fixed few-shot exemplars"),
    ("token_census", "data/dataset/token_census/token-census-v1.json", "model-specific prompt counts and eligibility"),
)

CHANGE_POLICY = (
    "After status=frozen, any substantive change to a locked artifact, model, "
    "condition, exclusion rule, metric, statistical test, runtime, or output "
    "contract requires a new experiment_version and rerunning every affected "
    "condition. No methodological choice may be changed after inspecting scored "
    "predictions or results."
)


def _census_preparation_preflights(
    environment: Mapping[str, str],
) -> dict[str, PreflightResult]:
    from .token_census_generation import _preparation_environ

    preparation_environment = _preparation_environ(environment)
    return {
        config_path: preflight_experiment(
            REPOSITORY_ROOT / config_path,
            online=False,
            environ=dict(preparation_environment),
        )
        for config_path in TOKEN_CENSUS_SCORED_CONFIG_PATHS
    }


def _validate_approved_census_aggregates(
    observed_primary: dict[str, object],
    observed_ablation: dict[str, object],
) -> None:
    primary_gate_fields = (
        "total_entries",
        "eligible",
        "excluded",
        "probe_context_overflow_count",
        "by_condition",
        "eligible_by_cell",
        "common_intersections",
        "excluded_length_bands",
        "short_sample_count",
        "all_short_cells_eligible",
    )
    primary_slots = observed_primary.get("by_slot")
    expected_primary_slots = EXPECTED_PRIMARY_CENSUS_AGGREGATE["by_slot"]
    if not isinstance(primary_slots, dict) or {
        slot: {
            key: values.get(key) for key in ("eligible", "excluded")
        }
        for slot, values in primary_slots.items()
        if isinstance(values, dict)
    } != {
        slot: {
            key: values[key] for key in ("eligible", "excluded")
        }
        for slot, values in expected_primary_slots.items()
    } or {
        key: observed_primary.get(key) for key in primary_gate_fields
    } != {
        key: EXPECTED_PRIMARY_CENSUS_AGGREGATE[key]
        for key in primary_gate_fields
    }:
        raise ValueError(
            "token census primary aggregate differs from the approved "
            "pre-freeze diagnostic"
        )

    ablation_gate_fields = (
        "total_entries",
        "eligible",
        "excluded",
        "probe_context_overflow_count",
        "paired_intersection",
        "reduction_coverage_gain",
    )
    ablation_variants = observed_ablation.get("by_variant")
    expected_ablation_variants = EXPECTED_ABLATION_CENSUS_AGGREGATE[
        "by_variant"
    ]
    if not isinstance(ablation_variants, dict) or {
        variant: {
            key: values.get(key) for key in ("eligible", "excluded")
        }
        for variant, values in ablation_variants.items()
        if isinstance(values, dict)
    } != {
        variant: {
            key: values[key] for key in ("eligible", "excluded")
        }
        for variant, values in expected_ablation_variants.items()
    } or {
        key: observed_ablation.get(key) for key in ablation_gate_fields
    } != {
        key: EXPECTED_ABLATION_CENSUS_AGGREGATE[key]
        for key in ablation_gate_fields
    }:
        raise ValueError(
            "token census ablation aggregate differs from the approved "
            "pre-freeze diagnostic"
        )


def _validate_effective_census_eligibility(
    primary_preflight: PreflightResult,
    ablation_preflight: PreflightResult,
) -> None:
    primary_effective = {
        variant.name: sum(
            (variant.name, sample.sample_id)
            not in primary_preflight.context_exclusions
            for sample in primary_preflight.selected_samples
        )
        for variant in primary_preflight.config.variants
    }
    if primary_effective != EXPECTED_PRIMARY_CENSUS_AGGREGATE[
        "eligible_by_cell"
    ]:
        raise ValueError(
            "effective primary context exclusions differ from the approved census"
        )
    ablation_effective = {
        variant.name: sum(
            (variant.name, sample.sample_id)
            not in ablation_preflight.context_exclusions
            for sample in ablation_preflight.selected_samples
        )
        for variant in ablation_preflight.config.variants
    }
    if ablation_effective != {
        "model_1_full": 11,
        "model_1_reduced": 11,
    }:
        raise ValueError(
            "effective ablation exclusions differ from the approved paired census"
        )


METHODOLOGY = {
    "condition_matrix": {
        "PRIMARY": {
            "scheduled_unique_cells": 9,
            "definition": (
                "3 model slots x [raw-zero shared baseline, raw-few, "
                "static-zero]"
            ),
        },
        "RQ1": {"view_cells": 3, "definition": "shared raw-zero baselines"},
        "RQ2": {"view_cells": 6, "definition": "shared baseline vs raw-few"},
        "RQ3": {"view_cells": 6, "definition": "shared baseline vs static-zero"},
        "ABLATION": {
            "scheduled_cells": 2,
            "definition": "model_1 raw/context_reduction on context_stress only",
        },
        "baseline_overlap": {
            "distinct_primary_condition_definitions": 9,
            "scheduled_primary_cells": 9,
            "physically_reacquired_baselines": 0,
            "avoided_duplicate_cells": 6,
            "policy": (
                "Each raw-zero baseline is acquired once and reused by all "
                "three RQ views; contrast analysis intersects eligible sample "
                "IDs without scheduling duplicate inference."
            ),
        },
    },
    "intended_model_candidates": {
        "model_1_anchor": "qwen2.5-coder:7b",
        "model_2": "codellama:7b-instruct",
        "model_3": "llama3.1:8b",
        "status": (
            "intended candidates only; exact installed tags, digests, "
            "quantizations, and contexts remain unresolved until preflight"
        ),
    },
    "few_shot_exemplars": {
        "schema_version": "few-shot-exemplar-v1.0.0",
        "count": 3,
        "roles": ["clean", "correctness", "runtime"],
        "source": "distinct parents in disjoint calibration pool only",
        "selection": "exact contiguous line range or uniquely resolved AST symbol",
        "max_snippet_chars": 1500,
        "max_source_lines": 50,
        "max_total_rendered_chars": 7500,
        "whole_program_examples": "forbidden",
        "selection_timing": "before benchmark predictions or results",
    },
    "repetitions": {
        "primary": 1,
        "stability_subset": 20,
        "stability_repetitions": 3,
        "selection_seed": 20260830,
    },
    "execution": {
        "warmup_runs_per_variant": 1,
        "order": "counterbalanced",
        "order_seed": 20260830,
        "timeout_seconds": 300,
        "transport_retries": 2,
        "retry_backoff_seconds": 1,
        "resume": "exact-manifest-only",
        "continue_after_task_failure": True,
        "continuable_failure_types": [
            "CompletionTruncatedError",
            "JSONDecodeError",
            "OllamaTransportError",
            "PredictionSchemaError",
            "SourceCoordinateError",
        ],
        "retry_policy": (
            "Only configured transient transport retries are automatic; failed "
            "task records are never retried without --retry-failed."
        ),
        "raw_response_integrity": (
            "Store model message content without whitespace normalization and "
            "hash the exact stored UTF-8 string; schema validation rejects any "
            "subsequent content/hash mismatch."
        ),
        "ollama_truncate": False,
        "ollama_context_error_envelope": (
            "HTTP 400 context overflow accepts a direct error object or one "
            "bounded JSON-string-encoded object with at most one nested error "
            "object; malformed and unrelated envelopes remain permanent protocol "
            "failures."
        ),
        "hardware_capacity_findings": (
            "Only measured unscored SMOKE tasks in declared diagnostic overflow "
            "bands may normalize OllamaContextOverflowError or "
            "ContextBudgetError as capacity_overflow; scored occurrences remain "
            "fatal."
        ),
        "hardware_diagnostic_output_failures": (
            "Only the explicitly configured hardware smoke may preserve "
            "response-present full-GPU JSON/schema/completion/coordinate failures "
            "as diagnostic_failure; public smoke and scored runs remain strict."
        ),
    },
    "context": {
        "num_ctx": 8192,
        "num_predict": 1536,
        "max_source_chars": 18000,
        "max_prompt_chars": 24000,
        "overflow_policy": "paired-exclusion",
        "hidden_truncation": "forbidden",
    },
    "token_census": {
        "schema_version": "token-census-v1.0.0",
        "path": "data/dataset/token_census/token-census-v1.json",
        "content_policy": (
            "Store only request/sample/condition/model identities, prompt hashes, "
            "token counts, probe-overflow facts, and eligibility; never source, "
            "prompt text, or output."
        ),
        "counted_prompt_policy": (
            "Count the exact fully rendered prompt for every selected request, "
            "including requests already excluded by coarse character policy; "
            "blank placeholders and prompt-identity drift are forbidden."
        ),
        "probe_context_lengths": {
            "primary_matrix": 16384,
            "ablation_context_reduction": 32768,
        },
        "probe_output_tokens": 1,
        "final_context_length": 8192,
        "final_output_tokens": 1536,
        "input_budget_tokens": 6656,
        "truncate": False,
        "prompt_count_cache_check": (
            "Two consecutive identical probes must report the same full prompt "
            "token count before census acquisition continues."
        ),
        "offline_preparation_environment": (
            "Internal offline prompt and aggregate preparation removes RunPod "
            "runtime identity keys only; census Git, Ollama, model, and final "
            "runtime facts come from their authoritative live probes."
        ),
        "observed_primary_aggregate": EXPECTED_PRIMARY_CENSUS_AGGREGATE,
        "observed_ablation_aggregate": EXPECTED_ABLATION_CENSUS_AGGREGATE,
        "eligibility": "prompt_tokens <= 6656",
        "authority": (
            "After exact census request identity validation, frozen token "
            "eligibility overrides coarse character guards. Coarse guards remain "
            "the fail-safe when no census is loaded."
        ),
        "pairing": (
            "Primary conditions are excluded directly and each planned contrast "
            "uses its common eligible sample intersection; stability and ablation "
            "apply paired exclusion across their variants."
        ),
    },
    "matching": {
        "version": "deterministic-matcher-v1.0.0",
        "automatic": "normalized category plus unique overlapping location without symbol conflict",
        "ambiguous": "recorded human adjudication with one-to-one constraint",
    },
    "metrics": {
        "primary": [
            "issue_micro_precision",
            "issue_micro_recall",
            "issue_micro_f1",
            "issue_macro_precision",
            "issue_macro_recall",
            "issue_macro_f1",
        ],
        "headline": "issue_micro_f1",
        "secondary": [
            "severity_accuracy",
            "exact_localization_accuracy",
            "verified_clean_false_positive_rate",
        ],
        "operational": [
            "json_validity",
            "schema_validity",
            "latency",
            "prompt_tokens",
            "completion_tokens",
            "throughput",
            "repeatability_jaccard",
            "issue_count_variation",
        ],
    },
    "statistics": {
        "bootstrap": {
            "confidence": 0.95,
            "resamples": 10000,
            "seed": 20260820,
            "unit": "paired_sample",
        },
        "test": "two-sided paired Wilcoxon signed-rank on per-sample F1",
        "correction": "Holm step-down within predeclared contrast family",
        "effect_size": "matched-pairs rank-biserial correlation",
    },
    "outputs": {
        "source_of_truth": "immutable manifest plus atomic per-task JSON records",
        "derived": ["records.jsonl", "metrics.csv", "summary.json"],
        "invalid_output": (
            "persist raw response, never score it as success, and continue later "
            "independent tasks only for the frozen continuable failure types"
        ),
    },
    "resolved_subsets": "UNRESOLVED_FINAL_REFERENCE_SUBSETS",
}


def _artifact(name: str, path: str, purpose: str, *, unresolved: bool) -> LockedArtifact:
    absolute = REPOSITORY_ROOT / path
    return LockedArtifact(
        name=name,
        path=path,
        sha256=(
            f"UNRESOLVED_{name.upper()}"
            if unresolved
            else sha256_path(absolute)
        ),
        purpose=purpose,
    )


def create_lock_template(
    experiment_version: str = "thesis-experiment-v1.2.0",
) -> ExperimentLock:
    return ExperimentLock(
        schema_version="experiment-lock-v1.0.0",
        experiment_version=experiment_version,
        status="template",
        frozen_at=None,
        change_policy=CHANGE_POLICY,
        static_artifacts=[
            _artifact(name, path, purpose, unresolved=False)
            for name, path, purpose in STATIC_ARTIFACTS
        ],
        private_artifacts=[
            _artifact(name, path, purpose, unresolved=True)
            for name, path, purpose in PRIVATE_ARTIFACTS
        ],
        models=[
            LockedModel(
                slot=slot,
                tag=f"${{{environment_name}}}",
                digest=f"UNRESOLVED_{slot.upper()}_DIGEST",
                quantization=f"UNRESOLVED_{slot.upper()}_QUANTIZATION",
                advertised_context_length=(
                    f"UNRESOLVED_{slot.upper()}_CONTEXT_LENGTH"
                ),
            )
            for slot, environment_name in (
                ("model_1", "OLLAMA_MODEL_1"),
                ("model_2", "OLLAMA_MODEL_2"),
                ("model_3", "OLLAMA_MODEL_3"),
            )
        ],
        environment={
            "runtime": "UNRESOLVED_FINAL_RUNTIME",
        },
        methodology=METHODOLOGY,
    )


def load_experiment_lock(path: str | Path = DEFAULT_LOCK_PATH) -> ExperimentLock:
    return ExperimentLock.model_validate_json(Path(path).read_text(encoding="utf-8"))


def verify_experiment_lock(
    lock: ExperimentLock,
    *,
    require_frozen: bool,
) -> tuple[str, ...]:
    if require_frozen and (lock.status != "frozen" or lock.unresolved_fields):
        unresolved = ", ".join(lock.unresolved_fields)
        raise ValueError(
            "scored inference requires a frozen experiment lock; unresolved: "
            f"{unresolved}"
        )
    for artifact in lock.static_artifacts:
        actual = sha256_path(REPOSITORY_ROOT / artifact.path)
        if actual != artifact.sha256:
            raise ValueError(
                f"experiment lock mismatch for {artifact.name}: {artifact.path}"
            )
    for artifact in lock.private_artifacts:
        if artifact.sha256.startswith("UNRESOLVED_"):
            continue
        artifact_path = REPOSITORY_ROOT / artifact.path
        if not artifact_path.exists() and not require_frozen:
            continue
        actual = sha256_path(artifact_path)
        if actual != artifact.sha256:
            raise ValueError(
                f"experiment lock mismatch for {artifact.name}: {artifact.path}"
            )
    return lock.unresolved_fields


def refresh_lock_template(
    path: str | Path = DEFAULT_LOCK_PATH,
    *,
    experiment_version: str | None = None,
) -> ExperimentLock:
    """Refresh pre-results static hashes and methodology without private data."""

    lock_path = Path(path)
    lock = load_experiment_lock(lock_path)
    if lock.status != "template":
        raise ValueError("only an unfrozen lock template may be refreshed")
    resolved_subsets = lock.methodology.get("resolved_subsets")
    if not isinstance(resolved_subsets, dict):
        raise ValueError("lock template does not contain resolved input subsets")
    methodology = dict(METHODOLOGY)
    methodology["resolved_subsets"] = resolved_subsets
    refreshed = ExperimentLock(
        schema_version=lock.schema_version,
        experiment_version=experiment_version or lock.experiment_version,
        status="template",
        frozen_at=None,
        change_policy=CHANGE_POLICY,
        static_artifacts=[
            _artifact(name, artifact_path, purpose, unresolved=False)
            for name, artifact_path, purpose in STATIC_ARTIFACTS
        ],
        private_artifacts=[
            next(
                (
                    artifact
                    for artifact in lock.private_artifacts
                    if artifact.name == name
                ),
                _artifact(name, artifact_path, purpose, unresolved=True),
            ).model_copy(update={"path": artifact_path, "purpose": purpose})
            for name, artifact_path, purpose in PRIVATE_ARTIFACTS
        ],
        models=lock.models,
        environment=lock.environment,
        methodology=methodology,
    )
    atomic_write_text(lock_path, refreshed.model_dump_json(indent=2) + "\n")
    return refreshed


def _fixed_environment(runtime: RuntimeSnapshot) -> dict[str, object]:
    return {
        "python_version": runtime.python_version,
        "execution_environment_id": runtime.execution_environment_id,
        "cloud_provider": runtime.cloud_provider,
        "cloud_region": runtime.cloud_region,
        "cloud_vm_sku": runtime.cloud_vm_sku,
        "cloud_purchase_model": runtime.cloud_purchase_model,
        "cloud_hourly_cost_usd": runtime.cloud_hourly_cost_usd,
        "python_implementation": runtime.python_implementation,
        "operating_system": runtime.operating_system,
        "machine": runtime.machine,
        "processor": runtime.processor,
        "logical_cpu_count": runtime.logical_cpu_count,
        "memory_bytes": runtime.memory_bytes,
        "accelerator": runtime.accelerator,
        "accelerator_driver_version": runtime.accelerator_driver_version,
        "accelerator_fingerprint_sha256": (
            runtime.accelerator_fingerprint_sha256
        ),
        "accelerator_memory_total_bytes": runtime.accelerator_memory_total_bytes,
        "cuda_version": runtime.cuda_version,
        "container_image_ref": runtime.container_image_ref,
        "container_template_id": runtime.container_template_id,
        "network_volume_id": runtime.network_volume_id,
        "ollama_version": runtime.ollama_version,
        "ollama_installer_sha256": runtime.ollama_installer_sha256,
        "package_versions": runtime.package_versions,
    }


def validate_frozen_environment(
    lock: ExperimentLock,
    *,
    runtime: RuntimeSnapshot,
    models: list[ModelSnapshot],
) -> None:
    if lock.environment != {"runtime": _fixed_environment(runtime)}:
        raise ValueError("current hardware/software runtime differs from experiment lock")
    current_models = {
        model.slot: (
            model.resolved_tag,
            model.digest,
            model.quantization_level,
            model.model_context_length,
        )
        for model in models
    }
    locked_models = {
        model.slot: (
            model.tag,
            model.digest,
            model.quantization,
            model.advertised_context_length,
        )
        for model in lock.models
        if model.slot in current_models
    }
    if current_models != locked_models:
        raise ValueError("current Ollama models differ from experiment lock")


def resolve_locked_inputs() -> dict[str, JsonValue]:
    """Validate every private input and derive the frozen evaluation subsets.

    The returned mapping replaces ``methodology.resolved_subsets``. It contains
    only dataset-derived identity, never a model tag, digest, or runtime fact.
    """

    benchmark_path = REPOSITORY_ROOT / "data/dataset/raw/samples.jsonl"
    calibration_path = REPOSITORY_ROOT / "data/dataset/calibration/samples.jsonl"
    samples = load_samples(
        benchmark_path,
        REPOSITORY_ROOT
        / "data/dataset/reference/benchmark/reference-v1.jsonl",
        scopes=(
            EvaluationScope.CORE,
            EvaluationScope.CONTEXT_STRESS,
            EvaluationScope.EXCLUDED,
        ),
    )
    if len(samples) != 200:
        raise ValueError(f"final experiment requires exactly 200 references, got {len(samples)}")
    calibration_records = load_diagnostic_samples(calibration_path)
    if len(calibration_records) != 15:
        raise ValueError(
            f"final calibration pool requires exactly 15 samples, got "
            f"{len(calibration_records)}"
        )
    benchmark_ids = {sample.sample_id for sample in samples}
    benchmark_hashes = {sample.code_sha256 for sample in samples}
    calibration_ids = {sample.sample_id for sample in calibration_records}
    calibration_hashes = {sample.code_sha256 for sample in calibration_records}
    if benchmark_ids & calibration_ids or benchmark_hashes & calibration_hashes:
        raise ValueError("benchmark and calibration pools are not disjoint")
    few_shot_artifact_hashes()
    exemplar_summary = few_shot_artifact_summary()
    if set(exemplar_summary["parent_sample_ids"]) & benchmark_ids:
        raise ValueError("few-shot exemplar parents overlap the scored benchmark")
    stability_config = load_experiment_config(
        REPOSITORY_ROOT / "experiments/configs/stability_subset.yaml"
    )
    primary_config = load_experiment_config(
        REPOSITORY_ROOT / "experiments/configs/primary_matrix.yaml"
    )
    assert primary_config.analysis_views_path is not None
    validate_primary_analysis_views(
        primary_config,
        load_primary_analysis_views(
            REPOSITORY_ROOT / primary_config.analysis_views_path
        ),
    )
    stability_samples = _selected_samples(stability_config, samples)
    core_sample_ids = [
        sample.sample_id
        for sample in samples
        if sample.reference.eligibility.scope == EvaluationScope.CORE
    ]
    context_sample_ids = [
        sample.sample_id
        for sample in samples
        if sample.reference.eligibility.scope == EvaluationScope.CONTEXT_STRESS
    ]
    if not core_sample_ids:
        raise ValueError("headline metrics require core samples")
    if not context_sample_ids:
        raise ValueError("context-reduction ablation requires context_stress samples")
    return {
        "benchmark_sample_order": [sample.sample_id for sample in samples],
        "core_sample_ids": core_sample_ids,
        "stability_sample_ids": [sample.sample_id for sample in stability_samples],
        "context_reduction_sample_ids": context_sample_ids,
        "calibration_sample_ids": sorted(calibration_ids),
        "few_shot_exemplars": exemplar_summary,
    }


def resolve_lock_inputs(path: str | Path = DEFAULT_LOCK_PATH) -> ExperimentLock:
    """Resolve dataset inputs while leaving model and runtime identity open.

    This is the pre-preflight step: the benchmark, final reference, calibration
    pool, few-shot exemplars, their rendered metadata, and the derived core,
    stability, and context-ablation subsets become verifiable hashes, but the
    lock stays ``template`` because exact model tags, digests, quantizations,
    contexts, and the final runtime are only observable during Azure preflight.
    """

    lock_path = Path(path)
    lock = load_experiment_lock(lock_path)
    if lock.status != "template":
        raise ValueError(
            "a frozen lock cannot be re-resolved; create a new experiment version"
        )
    verify_experiment_lock(lock, require_frozen=False)
    methodology = dict(lock.methodology)
    methodology["resolved_subsets"] = resolve_locked_inputs()
    resolved = ExperimentLock(
        schema_version=lock.schema_version,
        experiment_version=lock.experiment_version,
        status="template",
        frozen_at=None,
        change_policy=lock.change_policy,
        static_artifacts=lock.static_artifacts,
        private_artifacts=[
            (
                artifact
                if artifact.name == "token_census"
                else _artifact(
                    artifact.name,
                    artifact.path,
                    artifact.purpose,
                    unresolved=False,
                )
            )
            for artifact in lock.private_artifacts
        ],
        models=lock.models,
        environment=lock.environment,
        methodology=methodology,
    )
    atomic_write_text(lock_path, resolved.model_dump_json(indent=2) + "\n")
    return resolved


def finalize_experiment_lock(
    path: str | Path,
    *,
    client: OllamaClient | None = None,
    environ: dict[str, str] | None = None,
) -> ExperimentLock:
    lock_path = Path(path)
    lock = load_experiment_lock(lock_path)
    if lock.status != "template":
        raise ValueError(
            "a frozen lock cannot be finalized again; create a new experiment version"
        )
    verify_experiment_lock(lock, require_frozen=False)
    source_git = git_snapshot()
    if source_git.dirty:
        raise ValueError("commit all tracked work before finalizing the experiment lock")

    resolved_subsets = resolve_locked_inputs()

    environment = os.environ if environ is None else environ
    slots, missing = ModelSlots().resolve(
        {"model_1", "model_2", "model_3"},
        environ=environment,
        require_resolved=True,
    )
    if missing:
        raise ValueError("model slots remain unresolved")
    active_client = client or OllamaClient()
    ollama_version = active_client.version()
    runtime = runtime_snapshot(
        ollama_version,
        probe_accelerator=True,
        environ=dict(environment),
    )
    if runtime.execution_environment_id == "unlabeled-local":
        raise ValueError(
            "set EXPERIMENT_ENVIRONMENT_ID before finalizing the experiment lock"
        )
    models: list[LockedModel] = []
    for slot in ("model_1", "model_2", "model_3"):
        model = active_client.inspect_model(slots[slot])
        if (
            model.digest is None
            or model.quantization_level is None
            or model.context_length is None
        ):
            raise ValueError(
                f"Ollama must expose digest, quantization, and context for {slot}"
            )
        models.append(
            LockedModel(
                slot=slot,
                tag=model.name,
                digest=model.digest,
                quantization=model.quantization_level,
                advertised_context_length=model.context_length,
            )
        )
    if len({model.digest for model in models}) != 3:
        raise ValueError("all three locked model digests must be distinct")
    census_artifact = next(
        artifact
        for artifact in lock.private_artifacts
        if artifact.name == "token_census"
    )
    census = load_token_census(REPOSITORY_ROOT / census_artifact.path)
    if census.git_commit_sha != source_git.commit_sha:
        raise ValueError(
            "token census was not generated from the clean pre-freeze commit"
        )
    if census.ollama_version != ollama_version:
        raise ValueError("token census Ollama version differs from final runtime")
    census_models = {
        model.slot: (
            model.tag,
            model.digest,
            model.quantization,
            model.advertised_context_length,
        )
        for model in census.models
    }
    final_models = {
        model.slot: (
            model.tag,
            model.digest,
            model.quantization,
            model.advertised_context_length,
        )
        for model in models
    }
    if census_models != final_models:
        raise ValueError("token census model metadata differs from final lock")
    scored_preflights = _census_preparation_preflights(environment)
    primary_preflight = scored_preflights[TOKEN_CENSUS_SCORED_CONFIG_PATHS[0]]
    observed_primary = primary_census_aggregate(
        census,
        length_band_by_sample={
            sample.sample_id: sample.length_band
            for sample in primary_preflight.selected_samples
        },
    )
    observed_ablation = ablation_census_aggregate(census)
    _validate_approved_census_aggregates(
        observed_primary,
        observed_ablation,
    )
    ablation_preflight = scored_preflights[TOKEN_CENSUS_SCORED_CONFIG_PATHS[2]]
    _validate_effective_census_eligibility(
        primary_preflight,
        ablation_preflight,
    )
    methodology = dict(lock.methodology)
    methodology["resolved_subsets"] = resolved_subsets
    frozen = ExperimentLock(
        schema_version=lock.schema_version,
        experiment_version=lock.experiment_version,
        status="frozen",
        frozen_at=datetime.now(UTC),
        change_policy=lock.change_policy,
        static_artifacts=lock.static_artifacts,
        private_artifacts=[
            _artifact(
                artifact.name,
                artifact.path,
                artifact.purpose,
                unresolved=False,
            )
            for artifact in lock.private_artifacts
        ],
        models=models,
        environment={"runtime": _fixed_environment(runtime)},
        methodology=methodology,
    )
    atomic_write_text(lock_path, frozen.model_dump_json(indent=2) + "\n")
    return frozen
