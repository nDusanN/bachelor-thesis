"""Resumable deterministic batch runner with immutable provenance."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .artifacts import RunArtifactStore, atomic_write_json
from .dataset import Sample
from .evaluation import evaluate_run
from .ollama_client import OllamaClient
from .preflight import (
    REPOSITORY_ROOT,
    PreflightResult,
    assert_resume_compatible,
    create_manifest,
    preflight_experiment,
)
from .reviewer import ReviewRun, run_prepared_review
from .schemas.run import (
    CandidatePairSnapshot,
    EvaluationSnapshot,
    ResponseSnapshot,
    RunManifest,
    RunRecord,
    RunSummary,
    utc_now,
)


class ExperimentRunError(RuntimeError):
    """A fatal batch invariant or incompatible durable state stopped execution."""


CONTINUABLE_TASK_FAILURES = frozenset(
    {
        "CompletionTruncatedError",
        "JSONDecodeError",
        "OllamaTransportError",
        "PredictionSchemaError",
        "SourceCoordinateError",
    }
)
DIAGNOSTIC_OUTPUT_FAILURES = frozenset(
    {
        "JSONDecodeError",
        "PredictionSchemaError",
        "CompletionTruncatedError",
        "SourceCoordinateError",
    }
)


CSV_COLUMNS = [
    "manifest_id",
    "task_index",
    "status",
    "score_prediction",
    "included_in_metrics",
    "experiment",
    "research_question",
    "variant",
    "model_slot",
    "model",
    "model_digest",
    "preprocess",
    "preprocessor_version",
    "prompt",
    "prompt_version",
    "decoding_settings",
    "repetition",
    "sample_id",
    "sample_scope",
    "context_excluded",
    "context_exclusion_reason",
    "input_truncated",
    "prompt_chars",
    "prompt_bytes",
    "json_valid",
    "schema_valid",
    "match_final",
    "ambiguous_candidate_pairs",
    "tp",
    "fp",
    "fn",
    "precision",
    "recall",
    "f1",
    "severity_accuracy",
    "localization_accuracy",
    "latency_s",
    "prompt_tokens",
    "completion_tokens",
    "completion_tokens_per_second",
    "runtime_processor",
    "model_size_bytes",
    "model_size_vram_bytes",
    "model_vram_fraction",
    "runtime_context_length",
    "runtime_model_digest",
    "capacity_prompt_tokens",
    "capacity_effective_limit",
    "capacity_limit_source",
    "placement_error",
    "n_pred",
    "n_quality_findings",
    "n_reference",
    "verified_clean_control",
    "attempts",
    "error_type",
    "error",
]


@dataclass(frozen=True)
class ExperimentOutcome:
    run_dir: Path | None
    preflight: PreflightResult
    manifest: RunManifest | None
    summary: RunSummary | None


def _resolve_run_dir(configured: str, override: str | Path | None) -> Path:
    if override is not None:
        path = Path(override)
    else:
        path = Path(configured)
    return path if path.is_absolute() else REPOSITORY_ROOT / path


def _validate_run_dir(path: Path, preflight: PreflightResult) -> None:
    resolved = path.resolve()
    restricted_data = (REPOSITORY_ROOT / "data" / "dataset").resolve()
    if resolved == REPOSITORY_ROOT.resolve() or resolved.is_relative_to(restricted_data):
        raise ValueError(
            "run output must not be the repository root or restricted dataset tree"
        )
    for artifact_value in (
        preflight.dataset.samples_path,
        preflight.dataset.references_path,
    ):
        if artifact_value is None:
            continue
        artifact = Path(artifact_value)
        artifact = (
            artifact.resolve()
            if artifact.is_absolute()
            else (REPOSITORY_ROOT / artifact).resolve()
        )
        overlaps = (
            resolved == artifact
            or artifact.is_relative_to(resolved)
            or (artifact.is_dir() and resolved.is_relative_to(artifact))
        )
        if overlaps:
            raise ValueError(f"run output overlaps an input artifact: {artifact}")


def _response_snapshot(run: ReviewRun) -> ResponseSnapshot:
    return ResponseSnapshot(
        raw_response=run.raw_output,
        raw_response_sha256=hashlib.sha256(
            run.raw_output.encode("utf-8")
        ).hexdigest(),
        prediction=run.result,
        json_valid=run.json_valid,
        schema_valid=run.schema_valid,
        error_type=run.error_type,
        error_message=run.error,
        attempts=run.attempts,
        latency_s=run.latency_s,
        load_duration_s=run.load_duration_s,
        prompt_eval_duration_s=run.prompt_eval_duration_s,
        eval_duration_s=run.eval_duration_s,
        prompt_tokens=run.prompt_tokens,
        completion_tokens=run.completion_tokens,
        completion_tokens_per_second=run.completion_tokens_per_second,
        done_reason=run.done_reason,
        model_size_bytes=run.model_size_bytes,
        model_size_vram_bytes=run.model_size_vram_bytes,
        model_vram_fraction=run.model_vram_fraction,
        runtime_context_length=run.runtime_context_length,
        runtime_processor=run.runtime_processor,
        runtime_model_digest=run.runtime_model_digest,
        placement_error=run.placement_error,
        capacity_prompt_tokens=run.capacity_prompt_tokens,
        capacity_effective_limit=run.capacity_effective_limit,
        capacity_limit_source=run.capacity_limit_source,
    )


def _evaluation_snapshot(match, run: ReviewRun, reference_count: int) -> EvaluationSnapshot:
    if run.result is None:
        raise ValueError("valid evaluation requires a parsed prediction")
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
        prediction_count=len(run.result.issues),
        quality_finding_count=len(run.result.quality_findings),
        reference_count=reference_count,
        verified_clean_control=match.verified_clean_control,
    )


def _record_csv_row(record: RunRecord, manifest: RunManifest) -> dict[str, object]:
    response = record.response
    evaluation = record.evaluation
    digest_by_slot = {model.slot: model.digest or "" for model in manifest.models}
    scope_by_sample = {
        sample.sample_id: sample.scope for sample in manifest.dataset.samples
    }
    config = manifest.config
    return {
        "manifest_id": manifest.manifest_id,
        "task_index": record.task.index,
        "status": record.status,
        "score_prediction": record.task.score_prediction,
        "included_in_metrics": record.task.included_in_metrics,
        "experiment": config["name"],
        "research_question": config["research_question"],
        "variant": record.task.variant,
        "model_slot": record.task.model_slot,
        "model": record.task.model_tag,
        "model_digest": digest_by_slot[record.task.model_slot],
        "preprocess": record.request.preprocess,
        "preprocessor_version": record.request.preprocessor_version,
        "prompt": record.request.prompt,
        "prompt_version": manifest.contracts.prompt_version,
        "decoding_settings": json.dumps(
            config["decoding"], sort_keys=True, separators=(",", ":")
        ),
        "repetition": record.task.repetition,
        "sample_id": record.task.sample_id,
        "sample_scope": scope_by_sample[record.task.sample_id],
        "context_excluded": record.task.excluded,
        "context_exclusion_reason": record.task.exclusion_reason or "",
        "input_truncated": record.request.truncated,
        "prompt_chars": record.request.prompt_char_count,
        "prompt_bytes": record.request.prompt_byte_count,
        "json_valid": response.json_valid if response else "",
        "schema_valid": response.schema_valid if response else "",
        "match_final": evaluation.match_final if evaluation else "",
        "ambiguous_candidate_pairs": (
            len(evaluation.ambiguous_candidate_pairs) if evaluation else ""
        ),
        "tp": evaluation.tp if evaluation else "",
        "fp": evaluation.fp if evaluation else "",
        "fn": evaluation.fn if evaluation else "",
        "precision": evaluation.precision if evaluation else "",
        "recall": evaluation.recall if evaluation else "",
        "f1": evaluation.f1 if evaluation else "",
        "severity_accuracy": evaluation.severity_accuracy if evaluation else "",
        "localization_accuracy": (
            evaluation.localization_accuracy if evaluation else ""
        ),
        "latency_s": response.latency_s if response else "",
        "prompt_tokens": response.prompt_tokens if response else "",
        "completion_tokens": response.completion_tokens if response else "",
        "completion_tokens_per_second": (
            response.completion_tokens_per_second
            if response and response.completion_tokens_per_second is not None
            else ""
        ),
        "runtime_processor": response.runtime_processor if response else "",
        "model_size_bytes": response.model_size_bytes if response else "",
        "model_size_vram_bytes": (
            response.model_size_vram_bytes if response else ""
        ),
        "model_vram_fraction": response.model_vram_fraction if response else "",
        "runtime_context_length": (
            response.runtime_context_length if response else ""
        ),
        "runtime_model_digest": (
            response.runtime_model_digest if response else ""
        ),
        "capacity_prompt_tokens": (
            response.capacity_prompt_tokens
            if response
            and response.capacity_prompt_tokens is not None
            else ""
        ),
        "capacity_effective_limit": (
            response.capacity_effective_limit
            if response
            and response.capacity_effective_limit is not None
            else ""
        ),
        "capacity_limit_source": (
            response.capacity_limit_source
            if response and response.capacity_limit_source is not None
            else ""
        ),
        "placement_error": response.placement_error if response else "",
        "n_pred": evaluation.prediction_count if evaluation else "",
        "n_quality_findings": (
            evaluation.quality_finding_count if evaluation else ""
        ),
        "n_reference": evaluation.reference_count if evaluation else "",
        "verified_clean_control": (
            evaluation.verified_clean_control if evaluation else ""
        ),
        "attempts": response.attempts if response else 0,
        "error_type": record.failure_type or "",
        "error": record.failure_message or "",
    }


def _checkpoint(store: RunArtifactStore, manifest: RunManifest) -> list[RunRecord]:
    records = store.ordered_records(manifest)
    store.write_jsonl_checkpoint(records)
    store.write_csv_checkpoint(
        CSV_COLUMNS,
        (_record_csv_row(record, manifest) for record in records),
    )
    counts = {
        status: sum(record.status == status for record in records)
        for status in (
            "completed",
            "diagnostic",
            "diagnostic_failure",
            "capacity_overflow",
            "warmup",
            "excluded",
            "failed",
        )
    }
    atomic_write_json(
        store.run_dir / "progress.json",
        {
            "manifest_id": manifest.manifest_id,
            "updated_at": utc_now().isoformat(),
            "recorded_tasks": len(records),
            "scheduled_tasks": len(manifest.schedule),
            "status_counts": counts,
        },
    )
    return records


def _validate_existing_record(
    record: RunRecord,
    manifest: RunManifest,
    task,
) -> None:
    if record.manifest_id != manifest.manifest_id:
        raise ExperimentRunError(
            f"{task.task_id} belongs to a different manifest"
        )
    if record.task != task:
        raise ExperimentRunError(f"{task.task_id} does not match the manifest schedule")


def _is_diagnostic_output_failure(
    config,
    task,
    run: ReviewRun,
    *,
    expected_model_digest: str | None,
) -> bool:
    return (
        config.allow_diagnostic_output_failures
        and run.error_type in DIAGNOSTIC_OUTPUT_FAILURES
        and task.kind == "measured"
        and not task.score_prediction
        and run.runtime_processor == "gpu"
        and run.runtime_context_length == config.decoding.num_ctx
        and run.runtime_model_digest == expected_model_digest
        and run.placement_error is None
    )


def _summarize(
    manifest: RunManifest,
    records: list[RunRecord],
    elapsed_s: float,
) -> RunSummary:
    included = [record for record in records if record.task.included_in_metrics]
    completed = [record for record in included if record.status == "completed"]
    unresolved = sum(
        len(record.evaluation.ambiguous_candidate_pairs)
        for record in completed
        if record.evaluation is not None
    )
    failed = sum(record.status == "failed" for record in records)
    return RunSummary(
        manifest_id=manifest.manifest_id,
        completed_at=utc_now(),
        elapsed_s=elapsed_s,
        scheduled_tasks=len(manifest.schedule),
        measured_tasks=sum(task.kind == "measured" for task in manifest.schedule),
        completed_measured_tasks=len(completed),
        warmup_tasks=sum(record.status == "warmup" for record in records),
        diagnostic_tasks=sum(record.status == "diagnostic" for record in records),
        diagnostic_failure_tasks=sum(
            record.status == "diagnostic_failure" for record in records
        ),
        capacity_overflow_tasks=sum(
            record.status == "capacity_overflow" for record in records
        ),
        excluded_tasks=sum(record.status == "excluded" for record in records),
        failed_tasks=failed,
        unresolved_candidate_pairs=unresolved,
        final_metrics_ready=(
            failed == 0
            and len(completed) == len(included)
            and bool(completed)
            and unresolved == 0
        ),
    )


def run_experiment(
    config_path: str | Path,
    *,
    run_dir: str | Path | None = None,
    dry_run: bool = False,
    resume: bool = False,
    retry_failed: bool = False,
    allow_dirty: bool = False,
    client: OllamaClient | None = None,
    environ: dict[str, str] | None = None,
    progress: Callable[[int, int, str], None] | None = None,
) -> ExperimentOutcome:
    if dry_run and (resume or retry_failed):
        raise ValueError("dry-run cannot resume or retry records")
    if retry_failed and not resume:
        raise ValueError("--retry-failed requires --resume")

    active_client = client or OllamaClient()
    preflight = preflight_experiment(
        config_path,
        online=not dry_run,
        client=active_client,
        allow_dirty=allow_dirty,
        environ=environ,
    )
    if dry_run:
        return ExperimentOutcome(
            run_dir=None,
            preflight=preflight,
            manifest=None,
            summary=None,
        )

    output_dir = _resolve_run_dir(preflight.config.output_dir, run_dir)
    _validate_run_dir(output_dir, preflight)
    store = RunArtifactStore(output_dir)
    if output_dir.exists() and not output_dir.is_dir():
        raise FileExistsError(f"run output is not a directory: {output_dir}")
    if resume:
        manifest = store.load_manifest()
        assert_resume_compatible(manifest, preflight)
    else:
        if output_dir.exists() and any(output_dir.iterdir()):
            raise FileExistsError(
                f"new run directory must be empty: {output_dir}; "
                "use --resume for its existing manifest"
            )
        manifest = create_manifest(preflight)
        store.create_manifest(manifest)

    request_by_id = {request.request_id: request for request in preflight.requests}
    model_digest_by_slot = {
        model.slot: model.digest for model in manifest.models
    }
    sample_by_id = {sample.sample_id: sample for sample in preflight.selected_samples}
    prepared_by_request = {
        request_by_id[_request.request_id].request_id: preflight.prepared[
            (_request.variant, _request.sample_id)
        ]
        for _request in preflight.requests
    }

    completed_since_checkpoint = 0
    for task in manifest.schedule:
        total_tasks = len(manifest.schedule)
        existing = store.load_record(task.task_id)
        attempt_index = store.next_attempt_index(task.task_id)
        if existing is None and attempt_index > 1 and not retry_failed:
            raise ExperimentRunError(
                f"{task.task_id} has an archived failed attempt but no current "
                "record; resume with --retry-failed to authorize a new attempt"
            )
        if existing is not None:
            _validate_existing_record(existing, manifest, task)
            if existing.status != "failed":
                if progress is not None:
                    progress(task.index, total_tasks, f"resume-skip {existing.status}")
                continue
            if not retry_failed:
                if preflight.config.execution.continue_after_task_failure:
                    if existing.failure_type not in CONTINUABLE_TASK_FAILURES:
                        raise ExperimentRunError(
                            f"{task.task_id} contains non-continuable failure "
                            f"{existing.failure_type}"
                        )
                    if progress is not None:
                        progress(task.index, total_tasks, "resume-skip failed")
                    continue
                raise ExperimentRunError(
                    f"{task.task_id} previously failed with "
                    f"{existing.failure_type}; resume with --retry-failed to "
                    "make a new preserved attempt"
                )
            attempt_index = max(attempt_index, existing.attempt_index + 1)
            store.archive_failed_record(existing)

        request = request_by_id[task.request_id]
        record_started = utc_now()
        if progress is not None:
            progress(
                task.index,
                total_tasks,
                f"{task.kind} {task.variant} {task.sample_id}",
            )
        if task.excluded:
            record = RunRecord(
                schema_version="run-record-v1.0.0",
                manifest_id=manifest.manifest_id,
                attempt_index=attempt_index,
                status="excluded",
                task=task,
                request=request,
                started_at=record_started,
                completed_at=utc_now(),
                response=None,
                evaluation=None,
            )
            store.write_record(record)
            if progress is not None:
                progress(task.index, total_tasks, "excluded")
        else:
            prepared = prepared_by_request[task.request_id]
            run = run_prepared_review(
                prepared,
                model=task.model_tag,
                decoding=preflight.config.decoding,
                timeout_s=preflight.config.execution.sample_timeout_s,
                transport_retries=preflight.config.execution.transport_retries,
                retry_backoff_s=preflight.config.execution.retry_backoff_s,
                client=active_client,
                expected_model_digest=model_digest_by_slot[task.model_slot],
                require_runtime_placement=task.score_prediction,
            )
            response = _response_snapshot(run)
            if not run.is_valid:
                failure_type = run.error_type or "UnknownReviewFailure"
                failure_message = run.error or "review response was invalid"
                sample = sample_by_id[task.sample_id]
                is_capacity_overflow = (
                    failure_type
                    in {
                        "OllamaContextOverflowError",
                        "ContextBudgetError",
                    }
                    and task.kind == "measured"
                    and not task.score_prediction
                    and sample.length_band
                    in preflight.config.diagnostic_context_overflow_bands
                )
                is_diagnostic_failure = _is_diagnostic_output_failure(
                    preflight.config,
                    task,
                    run,
                    expected_model_digest=model_digest_by_slot[task.model_slot],
                )
                record = RunRecord(
                    schema_version="run-record-v1.0.0",
                    manifest_id=manifest.manifest_id,
                    attempt_index=attempt_index,
                    status=(
                        "capacity_overflow"
                        if is_capacity_overflow
                        else (
                            "diagnostic_failure"
                            if is_diagnostic_failure
                            else "failed"
                        )
                    ),
                    task=task,
                    request=request,
                    started_at=record_started,
                    completed_at=utc_now(),
                    response=response,
                    evaluation=None,
                    failure_type=failure_type,
                    failure_message=failure_message,
                )
                store.write_record(record)
                _checkpoint(store, manifest)
                if progress is not None:
                    progress(
                        task.index,
                        total_tasks,
                        (
                            f"capacity-overflow {run.prompt_tokens} tokens"
                            if is_capacity_overflow
                            else (
                                f"diagnostic-failure {failure_type}"
                                if is_diagnostic_failure
                                else f"failed {failure_type}"
                            )
                        ),
                    )
                if is_capacity_overflow or is_diagnostic_failure:
                    completed_since_checkpoint = 0
                    continue
                if (
                    not preflight.config.execution.continue_after_task_failure
                    or failure_type not in CONTINUABLE_TASK_FAILURES
                ):
                    raise ExperimentRunError(
                        f"{task.task_id} failed closed "
                        f"({failure_type}): {failure_message}"
                    )
                completed_since_checkpoint = 0
                continue
            if task.kind == "warmup":
                record = RunRecord(
                    schema_version="run-record-v1.0.0",
                    manifest_id=manifest.manifest_id,
                    attempt_index=attempt_index,
                    status="warmup",
                    task=task,
                    request=request,
                    started_at=record_started,
                    completed_at=utc_now(),
                    response=response,
                    evaluation=None,
                )
                store.write_record(record)
                if progress is not None:
                    progress(task.index, total_tasks, "warmup-complete")
            elif not task.score_prediction:
                record = RunRecord(
                    schema_version="run-record-v1.0.0",
                    manifest_id=manifest.manifest_id,
                    attempt_index=attempt_index,
                    status="diagnostic",
                    task=task,
                    request=request,
                    started_at=record_started,
                    completed_at=utc_now(),
                    response=response,
                    evaluation=None,
                )
                store.write_record(record)
                if progress is not None:
                    progress(task.index, total_tasks, "diagnostic-complete")
            else:
                sample = sample_by_id[task.sample_id]
                if not isinstance(sample, Sample):
                    raise ExperimentRunError(
                        "scored task is missing a frozen reference"
                    )
                try:
                    match = evaluate_run(
                        run.result,
                        sample.reference,
                        source_code=sample.code,
                    )
                    evaluation = _evaluation_snapshot(
                        match,
                        run,
                        len(sample.reference.accepted_primary_issues),
                    )
                except (TypeError, ValueError) as error:
                    record = RunRecord(
                        schema_version="run-record-v1.0.0",
                        manifest_id=manifest.manifest_id,
                        attempt_index=attempt_index,
                        status="failed",
                        task=task,
                        request=request,
                        started_at=record_started,
                        completed_at=utc_now(),
                        response=response,
                        evaluation=None,
                        failure_type=type(error).__name__,
                        failure_message=str(error),
                    )
                    store.write_record(record)
                    _checkpoint(store, manifest)
                    if progress is not None:
                        progress(
                            task.index,
                            total_tasks,
                            f"failed {type(error).__name__}",
                        )
                    raise ExperimentRunError(
                        f"{task.task_id} evaluation failed: {error}"
                    ) from error
                record = RunRecord(
                    schema_version="run-record-v1.0.0",
                    manifest_id=manifest.manifest_id,
                    attempt_index=attempt_index,
                    status="completed",
                    task=task,
                    request=request,
                    started_at=record_started,
                    completed_at=utc_now(),
                    response=response,
                    evaluation=evaluation,
                )
                store.write_record(record)
                if progress is not None:
                    progress(task.index, total_tasks, "measured-complete")

        completed_since_checkpoint += 1
        if (
            completed_since_checkpoint
            >= preflight.config.execution.checkpoint_every
        ):
            _checkpoint(store, manifest)
            completed_since_checkpoint = 0

    records = _checkpoint(store, manifest)
    active_elapsed_s = sum(
        (record.completed_at - record.started_at).total_seconds()
        for record in records
    )
    summary = _summarize(manifest, records, elapsed_s=active_elapsed_s)
    atomic_write_json(
        store.run_dir / "summary.json",
        summary.model_dump(mode="json"),
    )
    return ExperimentOutcome(
        run_dir=output_dir,
        preflight=preflight,
        manifest=manifest,
        summary=summary,
    )
