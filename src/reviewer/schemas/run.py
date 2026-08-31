"""Immutable run-manifest and durable per-task record contracts."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    AwareDatetime,
    Field,
    JsonValue,
    StringConstraints,
    model_validator,
)

from .common import (
    PREDICTION_SCHEMA_VERSION,
    REFERENCE_SCHEMA_VERSION,
    StrictModel,
)
from .prediction import ReviewResult


RUN_MANIFEST_VERSION = "run-manifest-v1.0.0"
RUN_RECORD_VERSION = "run-record-v1.0.0"
MATCH_ADJUDICATION_VERSION = "match-adjudication-v1.0.0"


def _canonical_sha256(value: object) -> str:
    serialized = json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


class GitSnapshot(StrictModel):
    commit_sha: str = Field(pattern=r"^[a-f0-9]{40,64}$")
    branch: str
    dirty: bool
    diff_sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")


class RuntimeSnapshot(StrictModel):
    execution_environment_id: str
    cloud_provider: str | None
    cloud_region: str | None
    cloud_vm_sku: str | None
    cloud_purchase_model: str | None
    cloud_hourly_cost_usd: float | None = Field(default=None, ge=0.0)
    python_version: str
    python_implementation: str
    operating_system: str
    machine: str
    processor: str | None
    logical_cpu_count: int | None = Field(default=None, ge=1)
    memory_bytes: int | None = Field(default=None, ge=1)
    accelerator: str | None
    accelerator_driver_version: str | None
    accelerator_fingerprint_sha256: str | None = Field(
        default=None,
        pattern=r"^[a-f0-9]{64}$",
    )
    accelerator_memory_total_bytes: int | None = Field(default=None, ge=1)
    accelerator_memory_free_bytes: int | None = Field(default=None, ge=0)
    cuda_version: str | None = None
    container_image_ref: str | None = None
    container_template_id: str | None = None
    network_volume_id: str | None = None
    ollama_version: str
    ollama_installer_sha256: str | None = Field(
        default=None,
        pattern=r"^[a-f0-9]{64}$",
    )
    package_versions: dict[str, str]
    hardware_probe_notes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_cloud_identity(self) -> "RuntimeSnapshot":
        cloud_fields = (
            self.cloud_provider,
            self.cloud_region,
            self.cloud_vm_sku,
            self.cloud_purchase_model,
        )
        if any(value is not None for value in cloud_fields) and any(
            value is None for value in cloud_fields
        ):
            raise ValueError("cloud runtime identity fields must be all set or all null")
        if self.cloud_provider == "runpod":
            if self.container_image_ref is None:
                raise ValueError("RunPod runtime requires RUNPOD_IMAGE_REF")
            if self.network_volume_id is None:
                raise ValueError("RunPod runtime requires RUNPOD_NETWORK_VOLUME_ID")
            if self.ollama_installer_sha256 is None:
                raise ValueError(
                    "RunPod runtime requires OLLAMA_INSTALLER_SHA256"
                )
            if self.accelerator_fingerprint_sha256 is None:
                raise ValueError("RunPod runtime requires a GPU fingerprint")
            if self.cloud_hourly_cost_usd is None:
                raise ValueError("RunPod runtime requires its hourly cost")
            normalized = self.container_image_ref.lower()
            if normalized.endswith(":latest") or (
                ":" not in self.container_image_ref
                and "@sha256:" not in self.container_image_ref
            ):
                raise ValueError("RunPod image must use an explicit non-latest tag or digest")
        return self


class ModelSnapshot(StrictModel):
    slot: Literal["model_1", "model_2", "model_3"]
    requested_tag: str
    resolved_tag: str
    digest: str | None
    digest_exposed: bool
    size_bytes: int | None = Field(default=None, ge=0)
    modified_at: str | None
    family: str | None
    parameter_size: str | None
    quantization_level: str | None
    model_context_length: int | None = Field(default=None, ge=1)
    vram_fit_assessment: Literal[
        "weights_exceed_vram",
        "weights_fit_kv_unknown",
        "unknown",
    ]
    model_size_to_vram_ratio: float | None = Field(default=None, ge=0.0)


class ContractSnapshot(StrictModel):
    experiment_config_version: str
    prediction_schema_version: Literal["review-prediction-v1.0.0"] = (
        PREDICTION_SCHEMA_VERSION
    )
    reference_schema_version: Literal["reference-annotation-v1.0.0"] = (
        REFERENCE_SCHEMA_VERSION
    )
    prompt_version: str
    system_prompt_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    auxiliary_prompt_artifact_sha256: dict[str, str] = Field(default_factory=dict)
    few_shot_exemplar_summary: dict[str, JsonValue] = Field(default_factory=dict)
    evaluator_version: str
    preprocessor_versions: dict[str, str]
    preprocessor_artifact_sha256: dict[str, str] = Field(default_factory=dict)
    experiment_lock_version: str | None = None
    experiment_lock_sha256: str | None = Field(
        default=None,
        pattern=r"^[a-f0-9]{64}$",
    )
    token_census_schema_version: str | None = None
    token_census_sha256: str | None = Field(
        default=None,
        pattern=r"^[a-f0-9]{64}$",
    )
    token_census_source_git_commit_sha: str | None = Field(
        default=None,
        pattern=r"^[a-f0-9]{40,64}$",
    )
    token_census_input_budget_tokens: int | None = Field(default=None, ge=1)
    token_census_entry_count: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def validate_token_census_contract(self) -> "ContractSnapshot":
        census_fields = (
            self.token_census_schema_version,
            self.token_census_sha256,
            self.token_census_source_git_commit_sha,
            self.token_census_input_budget_tokens,
            self.token_census_entry_count,
        )
        if any(value is not None for value in census_fields) and any(
            value is None for value in census_fields
        ):
            raise ValueError("token census contract fields must appear together")
        return self


class DatasetSampleSnapshot(StrictModel):
    sample_id: str
    code_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    reference_sha256: str | None = Field(
        default=None,
        pattern=r"^[a-f0-9]{64}$",
    )
    scope: str
    length_band: str
    selected: bool


class DatasetSnapshot(StrictModel):
    samples_path: str
    samples_artifact_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    references_path: str | None
    references_artifact_sha256: str | None = Field(
        default=None,
        pattern=r"^[a-f0-9]{64}$",
    )
    total_sample_count: int = Field(ge=1)
    selected_sample_count: int = Field(ge=1)
    scope_counts: dict[str, int]
    samples: list[DatasetSampleSnapshot]

    @model_validator(mode="after")
    def validate_reference_artifact(self) -> "DatasetSnapshot":
        if (self.references_path is None) != (
            self.references_artifact_sha256 is None
        ):
            raise ValueError("reference path and hash must appear together")
        has_reference_hashes = any(
            sample.reference_sha256 is not None for sample in self.samples
        )
        if has_reference_hashes != (self.references_path is not None):
            raise ValueError(
                "per-sample reference hashes must match reference artifact presence"
            )
        return self


class RequestSnapshot(StrictModel):
    request_id: str = Field(pattern=r"^REQ-[a-f0-9]{16}$")
    sample_id: str
    variant: str
    preprocess: str
    preprocessor_version: str
    prompt: str
    preprocessed_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    system_prompt_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    user_prompt_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    source_line_count: int = Field(ge=1)
    source_char_count: int = Field(ge=0)
    included_source_line_count: int = Field(ge=0)
    excluded_source_line_ranges: list[str]
    prompt_char_count: int = Field(ge=0)
    prompt_byte_count: int = Field(ge=0)
    preprocessor_metadata: dict[str, bool | int | float | str | None]
    truncated: bool
    directly_excluded: bool
    direct_exclusion_reason: str | None


class ScheduleEntry(StrictModel):
    index: int = Field(ge=1)
    task_id: str = Field(pattern=r"^TASK-[a-f0-9]{20}$")
    kind: Literal["warmup", "measured"]
    variant: str
    model_slot: Literal["model_1", "model_2", "model_3"]
    model_tag: str
    sample_id: str
    repetition: int = Field(ge=0)
    request_id: str
    score_prediction: bool
    included_in_metrics: bool
    excluded: bool
    exclusion_reason: str | None

    @model_validator(mode="after")
    def validate_disposition(self) -> "ScheduleEntry":
        if self.kind == "warmup":
            if self.repetition != 0 or self.included_in_metrics:
                raise ValueError("warmups use repetition=0 and are excluded from metrics")
        elif self.repetition < 1:
            raise ValueError("measured tasks require repetition >= 1")
        if self.excluded != (self.exclusion_reason is not None):
            raise ValueError("excluded tasks require exactly one exclusion reason")
        if self.excluded and self.included_in_metrics:
            raise ValueError("excluded tasks cannot enter metrics")
        if self.kind == "warmup" and self.score_prediction:
            raise ValueError("warmups cannot be scored")
        if self.included_in_metrics != (
            self.kind == "measured"
            and self.score_prediction
            and not self.excluded
        ):
            raise ValueError("included_in_metrics must match task kind/disposition")
        return self


class RunManifest(StrictModel):
    schema_version: Literal["run-manifest-v1.0.0"]
    manifest_id: str = Field(pattern=r"^RUN-[0-9]{8}T[0-9]{6}Z-[a-f0-9]{12}$")
    created_at: AwareDatetime
    config_path: str
    config_source_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    normalized_config_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    config: dict[str, JsonValue]
    git: GitSnapshot
    runtime: RuntimeSnapshot
    models: list[ModelSnapshot]
    contracts: ContractSnapshot
    dataset: DatasetSnapshot
    requests: list[RequestSnapshot]
    schedule: list[ScheduleEntry]
    schedule_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")

    @model_validator(mode="after")
    def validate_manifest_sets(self) -> "RunManifest":
        task_ids = [entry.task_id for entry in self.schedule]
        if len(task_ids) != len(set(task_ids)):
            raise ValueError("manifest task IDs must be unique")
        if [entry.index for entry in self.schedule] != list(
            range(1, len(self.schedule) + 1)
        ):
            raise ValueError("manifest schedule indexes must be contiguous")
        request_ids = [request.request_id for request in self.requests]
        if len(request_ids) != len(set(request_ids)):
            raise ValueError("manifest request IDs must be unique")
        for request in self.requests:
            expected_request_id = (
                "REQ-"
                + _canonical_sha256(
                    {
                        "sample_id": request.sample_id,
                        "variant": request.variant,
                        "preprocessed_sha256": request.preprocessed_sha256,
                        "system_sha256": request.system_prompt_sha256,
                        "user_sha256": request.user_prompt_sha256,
                    }
                )[:16]
            )
            if request.request_id != expected_request_id:
                raise ValueError("request ID does not match request hashes")
        known_requests = set(request_ids)
        if any(entry.request_id not in known_requests for entry in self.schedule):
            raise ValueError("schedule references an unknown request")
        if self.normalized_config_sha256 != _canonical_sha256(self.config):
            raise ValueError("normalized config hash does not match manifest config")
        schedule_hash = _canonical_sha256(
            [entry.model_dump(mode="json") for entry in self.schedule]
        )
        if self.schedule_sha256 != schedule_hash:
            raise ValueError("schedule hash does not match manifest schedule")
        return self


class CandidatePairSnapshot(StrictModel):
    prediction_id: str
    reference_issue_id: str
    line_overlap: bool
    symbol_match: bool
    symbol_conflict: bool


class MatchAdjudicationRecord(StrictModel):
    schema_version: Literal["match-adjudication-v1.0.0"]
    manifest_id: str = Field(pattern=r"^RUN-[0-9]{8}T[0-9]{6}Z-[a-f0-9]{12}$")
    task_id: str = Field(pattern=r"^TASK-[a-f0-9]{20}$")
    prediction_id: str = Field(pattern=r"^PRED-[0-9]{3,}$")
    reference_issue_id: str = Field(
        pattern=r"^[a-z0-9][a-z0-9._-]*:PRI-[0-9]{3,}$"
    )
    same_issue: bool
    adjudicator: str = Field(min_length=2)
    rationale: str = Field(min_length=5)
    decided_at: AwareDatetime


class EvaluationSnapshot(StrictModel):
    match_final: bool
    ambiguous_candidate_pairs: list[CandidatePairSnapshot]
    tp: int = Field(ge=0)
    fp: int = Field(ge=0)
    fn: int = Field(ge=0)
    precision: float = Field(ge=0.0, le=1.0)
    recall: float = Field(ge=0.0, le=1.0)
    f1: float = Field(ge=0.0, le=1.0)
    severity_accuracy: float = Field(ge=0.0, le=1.0)
    localization_accuracy: float = Field(ge=0.0, le=1.0)
    prediction_count: int = Field(ge=0)
    quality_finding_count: int = Field(ge=0)
    reference_count: int = Field(ge=0)
    verified_clean_control: bool

    @model_validator(mode="after")
    def validate_counts(self) -> "EvaluationSnapshot":
        if self.tp + self.fp != self.prediction_count:
            raise ValueError("TP + FP must equal prediction_count")
        if self.tp + self.fn != self.reference_count:
            raise ValueError("TP + FN must equal reference_count")
        if self.match_final and self.ambiguous_candidate_pairs:
            raise ValueError("final matches cannot retain ambiguous candidate pairs")
        expected_precision = (
            self.tp / self.prediction_count
            if self.prediction_count
            else (1.0 if self.reference_count == 0 else 0.0)
        )
        expected_recall = (
            self.tp / self.reference_count
            if self.reference_count
            else (1.0 if self.prediction_count == 0 else 0.0)
        )
        if (
            abs(self.precision - expected_precision) > 1e-12
            or abs(self.recall - expected_recall) > 1e-12
        ):
            raise ValueError("precision/recall are inconsistent with issue counts")
        expected_f1 = (
            2 * self.precision * self.recall / (self.precision + self.recall)
            if self.precision + self.recall
            else 0.0
        )
        if abs(self.f1 - expected_f1) > 1e-12:
            raise ValueError("F1 is inconsistent with precision and recall")
        return self


class ResponseSnapshot(StrictModel):
    raw_response: Annotated[
        str,
        StringConstraints(strip_whitespace=False),
    ]
    raw_response_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    prediction: ReviewResult | None
    json_valid: bool
    schema_valid: bool
    error_type: str | None
    error_message: str | None
    attempts: int = Field(ge=0)
    latency_s: float = Field(ge=0.0)
    load_duration_s: float = Field(ge=0.0)
    prompt_eval_duration_s: float = Field(ge=0.0)
    eval_duration_s: float = Field(ge=0.0)
    prompt_tokens: int = Field(ge=0)
    completion_tokens: int = Field(ge=0)
    completion_tokens_per_second: float | None = Field(default=None, ge=0.0)
    done_reason: str | None
    model_size_bytes: int | None = Field(default=None, ge=0)
    model_size_vram_bytes: int | None = Field(default=None, ge=0)
    model_vram_fraction: float | None = Field(default=None, ge=0.0, le=1.0)
    runtime_context_length: int | None = Field(default=None, ge=1)
    runtime_processor: Literal["gpu", "cpu", "partial_gpu_cpu"] | None = None
    runtime_model_digest: str | None = None
    placement_error: str | None = None
    capacity_prompt_tokens: int | None = Field(default=None, ge=1)
    capacity_effective_limit: int | None = Field(default=None, ge=1)
    capacity_limit_source: Literal[
        "ollama_context",
        "fixed_input_budget",
    ] | None = None

    @model_validator(mode="after")
    def validate_response_state(self) -> "ResponseSnapshot":
        actual_hash = hashlib.sha256(self.raw_response.encode("utf-8")).hexdigest()
        if self.raw_response_sha256 != actual_hash:
            raise ValueError("raw response hash does not match raw_response")
        if self.schema_valid and (not self.json_valid or self.prediction is None):
            raise ValueError("schema-valid responses require a parsed prediction")
        if not self.schema_valid and self.prediction is not None:
            raise ValueError("invalid responses cannot expose a parsed prediction")
        if (self.error_type is None) != (self.error_message is None):
            raise ValueError("response errors require both type and message")
        placement_fields = (
            self.model_size_bytes,
            self.model_size_vram_bytes,
            self.model_vram_fraction,
            self.runtime_context_length,
            self.runtime_processor,
            self.runtime_model_digest,
        )
        if any(value is not None for value in placement_fields) and any(
            value is None for value in placement_fields
        ):
            raise ValueError("runtime placement fields must be complete")
        if self.placement_error is not None and self.runtime_processor is not None:
            raise ValueError("placement error and placement data are mutually exclusive")
        capacity_fields = (
            self.capacity_prompt_tokens,
            self.capacity_effective_limit,
            self.capacity_limit_source,
        )
        if any(value is not None for value in capacity_fields) and any(
            value is None for value in capacity_fields
        ):
            raise ValueError("capacity token facts must appear together")
        capacity_error_sources = {
            "OllamaContextOverflowError": "ollama_context",
            "ContextBudgetError": "fixed_input_budget",
        }
        if any(value is not None for value in capacity_fields) != (
            self.error_type in capacity_error_sources
        ):
            raise ValueError(
                "capacity token facts require an explicit capacity error"
            )
        if (
            self.error_type in capacity_error_sources
            and self.capacity_limit_source
            != capacity_error_sources[self.error_type]
        ):
            raise ValueError("capacity limit source differs from error type")
        if (
            self.capacity_prompt_tokens is not None
            and self.capacity_prompt_tokens != self.prompt_tokens
        ):
            raise ValueError("capacity prompt tokens differ from response count")
        return self


class RunRecord(StrictModel):
    schema_version: Literal["run-record-v1.0.0"]
    manifest_id: str
    attempt_index: int = Field(default=1, ge=1)
    status: Literal[
        "completed",
        "diagnostic",
        "diagnostic_failure",
        "capacity_overflow",
        "warmup",
        "excluded",
        "failed",
    ]
    task: ScheduleEntry
    request: RequestSnapshot
    started_at: AwareDatetime
    completed_at: AwareDatetime
    response: ResponseSnapshot | None
    evaluation: EvaluationSnapshot | None
    failure_type: str | None = None
    failure_message: str | None = None

    @model_validator(mode="after")
    def validate_record_state(self) -> "RunRecord":
        if self.completed_at < self.started_at:
            raise ValueError("record completion cannot precede its start")
        if self.request.request_id != self.task.request_id:
            raise ValueError("record request does not match scheduled task")
        if (
            self.request.variant != self.task.variant
            or self.request.sample_id != self.task.sample_id
        ):
            raise ValueError("record request identity does not match scheduled task")
        if (self.failure_type is None) != (self.failure_message is None):
            raise ValueError("record failures require both type and message")
        if self.status == "excluded":
            if (
                not self.task.excluded
                or self.response is not None
                or self.evaluation is not None
                or self.failure_type is not None
            ):
                raise ValueError("excluded records cannot contain responses or evaluation")
        elif self.status == "failed":
            if self.response is None or self.evaluation is not None or self.failure_type is None:
                raise ValueError("failed records require a response and explicit failure")
        elif self.status == "warmup":
            if (
                self.task.kind != "warmup"
                or self.response is None
                or not self.response.schema_valid
                or self.evaluation is not None
                or self.failure_type is not None
            ):
                raise ValueError("warmup records require one valid unscored response")
        elif self.status == "diagnostic":
            if (
                self.task.kind != "measured"
                or self.task.score_prediction
                or self.response is None
                or not self.response.schema_valid
                or self.evaluation is not None
                or self.failure_type is not None
            ):
                raise ValueError(
                    "diagnostic records require one valid unscored response"
                )
        elif self.status == "diagnostic_failure":
            if (
                self.task.kind != "measured"
                or self.task.score_prediction
                or self.response is None
                or self.response.runtime_processor != "gpu"
                or self.response.error_type
                not in {
                    "JSONDecodeError",
                    "PredictionSchemaError",
                    "CompletionTruncatedError",
                    "SourceCoordinateError",
                }
                or self.evaluation is not None
                or self.failure_type != self.response.error_type
            ):
                raise ValueError(
                    "diagnostic-failure records require a typed unscored "
                    "output failure with full-GPU placement"
                )
        elif self.status == "capacity_overflow":
            if (
                self.task.kind != "measured"
                or self.task.score_prediction
                or self.response is None
                or self.response.error_type
                not in {
                    "OllamaContextOverflowError",
                    "ContextBudgetError",
                }
                or self.evaluation is not None
                or self.failure_type != self.response.error_type
            ):
                raise ValueError(
                    "capacity-overflow records require one typed unscored "
                    "context-capacity finding"
                )
        elif (
            self.task.kind != "measured"
            or not self.task.score_prediction
            or self.response is None
            or not self.response.schema_valid
            or self.evaluation is None
            or self.failure_type is not None
        ):
            raise ValueError("completed records require a valid measured evaluation")
        return self


class RunSummary(StrictModel):
    manifest_id: str
    completed_at: AwareDatetime
    elapsed_s: float = Field(ge=0.0)
    scheduled_tasks: int = Field(ge=0)
    measured_tasks: int = Field(ge=0)
    completed_measured_tasks: int = Field(ge=0)
    warmup_tasks: int = Field(ge=0)
    diagnostic_tasks: int = Field(ge=0)
    diagnostic_failure_tasks: int = Field(default=0, ge=0)
    capacity_overflow_tasks: int = Field(default=0, ge=0)
    excluded_tasks: int = Field(ge=0)
    failed_tasks: int = Field(ge=0)
    unresolved_candidate_pairs: int = Field(ge=0)
    final_metrics_ready: bool


def utc_now() -> datetime:
    from datetime import UTC

    return datetime.now(UTC)
