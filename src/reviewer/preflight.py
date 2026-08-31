"""Offline/online validation and deterministic schedule construction."""

from __future__ import annotations

import hashlib
import importlib.metadata
import csv
import io
import json
import os
import platform
import random
import re
import shutil
import subprocess
from collections import Counter
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path

from .artifacts import canonical_json
from .config import (
    MODEL_PLACEHOLDER,
    ExperimentConfig,
    RunVariant,
    load_experiment_config,
    load_primary_analysis_views,
    validate_primary_analysis_views,
)
from .dataset import ReviewSample, load_diagnostic_samples, load_samples
from .ollama_client import OllamaClient
from .preprocessing import PREPROCESSOR_VERSIONS, PreprocessResult, preprocess_code
from .preprocessing.static_analysis import PYLINT_CONFIG_PATH
from .prompting.few_shot import (
    few_shot_artifact_hashes,
    few_shot_artifact_summary,
)
from .reviewer import PreparedReview, prepare_review
from .schemas.reference import EvaluationScope
from .schemas.run import (
    ContractSnapshot,
    DatasetSampleSnapshot,
    DatasetSnapshot,
    GitSnapshot,
    ModelSnapshot,
    RequestSnapshot,
    RunManifest,
    RuntimeSnapshot,
    ScheduleEntry,
)
from .schemas.census import TokenCensus
from .token_census import (
    TOKEN_CENSUS_PRIMARY_CONFIG_PATH,
    census_exclusions,
    load_token_census,
    token_census_format_sha256,
    validate_census_models,
)


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SYSTEM_PROMPT_PATH = REPOSITORY_ROOT / "prompts" / "system_prompt.txt"
VERSIONED_PACKAGES = (
    "pydantic",
    "requests",
    "python-dotenv",
    "PyYAML",
    "pylint",
    "scipy",
    "pandas",
    "numpy",
    "typer",
    "rich",
)


class PreflightError(RuntimeError):
    """The run is not safe to start."""


def sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_path(path: Path) -> str:
    if path.is_file():
        return sha256_file(path)
    if not path.is_dir():
        raise FileNotFoundError(f"artifact path does not exist: {path}")
    digest = hashlib.sha256()
    files = sorted(
        candidate
        for candidate in path.rglob("*")
        if candidate.is_file()
        and not any(part.startswith(".") for part in candidate.relative_to(path).parts)
        and "__pycache__" not in candidate.parts
    )
    if not files:
        raise ValueError(f"artifact directory contains no files: {path}")
    for candidate in files:
        relative = candidate.relative_to(path).as_posix().encode("utf-8")
        digest.update(len(relative).to_bytes(8, "big"))
        digest.update(relative)
        content_digest = bytes.fromhex(sha256_file(candidate))
        digest.update(content_digest)
    return digest.hexdigest()


def _display_path(path: Path) -> str:
    resolved = path.resolve()
    try:
        return resolved.relative_to(REPOSITORY_ROOT.resolve()).as_posix()
    except ValueError:
        return str(resolved)


def _resolve_repository_path(value: str | Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else REPOSITORY_ROOT / path


def _run_command(arguments: list[str]) -> str:
    try:
        result = subprocess.run(
            arguments,
            cwd=REPOSITORY_ROOT,
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise PreflightError(f"command failed: {' '.join(arguments)}: {error}") from error
    return result.stdout.strip()


def git_snapshot() -> GitSnapshot:
    commit = _run_command(["git", "rev-parse", "HEAD"])
    branch = _run_command(["git", "branch", "--show-current"])
    status = _run_command(["git", "status", "--porcelain", "--untracked-files=all"])
    dirty = bool(status)
    diff_sha = None
    if dirty:
        tracked_diff = subprocess.run(
            ["git", "diff", "--binary", "HEAD"],
            cwd=REPOSITORY_ROOT,
            capture_output=True,
            timeout=30,
            check=True,
        ).stdout
        untracked_output = subprocess.run(
            ["git", "ls-files", "--others", "--exclude-standard", "-z"],
            cwd=REPOSITORY_ROOT,
            capture_output=True,
            timeout=30,
            check=True,
        ).stdout
        fingerprint = hashlib.sha256()
        fingerprint.update(status.encode("utf-8"))
        fingerprint.update(tracked_diff)
        for raw_name in sorted(filter(None, untracked_output.split(b"\0"))):
            relative_name = os.fsdecode(raw_name)
            candidate = REPOSITORY_ROOT / relative_name
            fingerprint.update(len(raw_name).to_bytes(8, "big"))
            fingerprint.update(raw_name)
            if candidate.is_symlink():
                fingerprint.update(os.fsencode(os.readlink(candidate)))
            elif candidate.is_file():
                fingerprint.update(bytes.fromhex(sha256_file(candidate)))
        diff_sha = fingerprint.hexdigest()
    return GitSnapshot(
        commit_sha=commit,
        branch=branch,
        dirty=dirty,
        diff_sha256=diff_sha,
    )


def _memory_bytes(notes: list[str]) -> int | None:
    if platform.system() == "Darwin":
        try:
            return int(_run_command(["sysctl", "-n", "hw.memsize"]))
        except (PreflightError, ValueError) as error:
            notes.append(f"memory probe failed: {error}")
            return None
    meminfo = Path("/proc/meminfo")
    if meminfo.exists():
        for line in meminfo.read_text(encoding="utf-8").splitlines():
            if line.startswith("MemTotal:"):
                fields = line.split()
                if len(fields) >= 2 and fields[1].isdigit():
                    return int(fields[1]) * 1024
    notes.append("memory size unavailable")
    return None


def _processor(notes: list[str]) -> str | None:
    processor = platform.processor().strip()
    if processor:
        return processor
    if platform.system() == "Darwin":
        try:
            return _run_command(["sysctl", "-n", "machdep.cpu.brand_string"])
        except PreflightError as error:
            notes.append(f"processor probe failed: {error}")
    notes.append("processor model unavailable")
    return None


def _accelerator_probe() -> tuple[
    str | None,
    str | None,
    str | None,
    int | None,
    int | None,
    tuple[str, ...],
]:
    notes: list[str] = []
    if platform.system() == "Darwin" and shutil.which("system_profiler"):
        try:
            raw = _run_command(
                [
                    "system_profiler",
                    "SPDisplaysDataType",
                    "-json",
                    "-detailLevel",
                    "mini",
                ]
            )
            data = json.loads(raw)
            displays = data.get("SPDisplaysDataType", [])
            names = [
                display.get("sppci_model")
                for display in displays
                if isinstance(display, dict)
                and isinstance(display.get("sppci_model"), str)
            ]
            if names:
                return (
                    ", ".join(sorted(set(names))),
                    None,
                    None,
                    None,
                    None,
                    tuple(notes),
                )
        except (PreflightError, ValueError, TypeError) as error:
            notes.append(f"accelerator probe failed: {error}")
    if shutil.which("nvidia-smi"):
        try:
            value = _run_command(
                [
                    "nvidia-smi",
                    "--query-gpu=name,driver_version,memory.total,memory.free,uuid",
                    "--format=csv,noheader,nounits",
                ]
            )
            if value:
                rows = list(csv.reader(io.StringIO(value)))
                if any(len(row) != 5 for row in rows):
                    raise ValueError("unexpected nvidia-smi CSV shape")
                names = [row[0].strip() for row in rows]
                drivers = {row[1].strip() for row in rows}
                total_mib = sum(int(row[2].strip()) for row in rows)
                free_mib = sum(int(row[3].strip()) for row in rows)
                fingerprint = sha256_bytes(
                    "\n".join(sorted(row[4].strip() for row in rows)).encode(
                        "utf-8"
                    )
                )
                return (
                    "; ".join(names),
                    ", ".join(sorted(drivers)),
                    fingerprint,
                    total_mib * 1024 * 1024,
                    free_mib * 1024 * 1024,
                    tuple(notes),
                )
        except (PreflightError, ValueError) as error:
            notes.append(f"accelerator probe failed: {error}")
    notes.append("accelerator metadata unavailable")
    return None, None, None, None, None, tuple(notes)


def _cuda_version(notes: list[str]) -> str | None:
    if not shutil.which("nvidia-smi"):
        return None
    try:
        output = _run_command(["nvidia-smi"])
    except PreflightError as error:
        notes.append(f"CUDA version probe failed: {error}")
        return None
    match = re.search(r"CUDA Version:\s*([0-9.]+)", output)
    if match is None:
        notes.append("CUDA version unavailable in nvidia-smi output")
        return None
    return match.group(1)


def runtime_snapshot(
    ollama_version: str,
    *,
    probe_accelerator: bool,
    environ: dict[str, str] | None = None,
) -> RuntimeSnapshot:
    environment = os.environ if environ is None else environ
    notes: list[str] = []
    versions = {
        str(distribution.metadata["Name"]): distribution.version
        for distribution in importlib.metadata.distributions()
        if distribution.metadata.get("Name")
    }
    normalized_versions = {
        name.lower().replace("_", "-"): version
        for name, version in versions.items()
    }
    for package in VERSIONED_PACKAGES:
        normalized = package.lower().replace("_", "-")
        if normalized not in normalized_versions:
            versions[package] = "not-installed"
    if probe_accelerator:
        (
            accelerator,
            accelerator_driver,
            accelerator_fingerprint,
            accelerator_memory_total,
            accelerator_memory_free,
            accelerator_notes,
        ) = _accelerator_probe()
        notes.extend(accelerator_notes)
        cuda_version = _cuda_version(notes)
    else:
        accelerator = None
        accelerator_driver = None
        accelerator_fingerprint = None
        accelerator_memory_total = None
        accelerator_memory_free = None
        cuda_version = None
        notes.append("accelerator not probed in offline mode")
    return RuntimeSnapshot(
        execution_environment_id=(
            environment.get("EXPERIMENT_ENVIRONMENT_ID") or "unlabeled-local"
        ),
        cloud_provider=environment.get("CLOUD_PROVIDER") or None,
        cloud_region=environment.get("CLOUD_REGION") or None,
        cloud_vm_sku=environment.get("CLOUD_VM_SKU") or None,
        cloud_purchase_model=environment.get("CLOUD_PURCHASE_MODEL") or None,
        cloud_hourly_cost_usd=(
            float(environment["RUNPOD_HOURLY_COST_USD"])
            if environment.get("RUNPOD_HOURLY_COST_USD")
            else None
        ),
        python_version=platform.python_version(),
        python_implementation=platform.python_implementation(),
        operating_system=platform.platform(),
        machine=platform.machine(),
        processor=_processor(notes),
        logical_cpu_count=os.cpu_count(),
        memory_bytes=_memory_bytes(notes),
        accelerator=accelerator,
        accelerator_driver_version=accelerator_driver,
        accelerator_fingerprint_sha256=accelerator_fingerprint,
        accelerator_memory_total_bytes=accelerator_memory_total,
        accelerator_memory_free_bytes=accelerator_memory_free,
        cuda_version=cuda_version,
        container_image_ref=environment.get("RUNPOD_IMAGE_REF") or None,
        container_template_id=environment.get("RUNPOD_TEMPLATE_ID") or None,
        network_volume_id=environment.get("RUNPOD_NETWORK_VOLUME_ID") or None,
        ollama_version=ollama_version,
        ollama_installer_sha256=(
            environment.get("OLLAMA_INSTALLER_SHA256") or None
        ),
        package_versions=dict(sorted(versions.items(), key=lambda item: item[0].lower())),
        hardware_probe_notes=notes,
    )


def _compact_ranges(lines: tuple[int, ...]) -> list[str]:
    if not lines:
        return []
    ranges: list[str] = []
    start = previous = lines[0]
    for line in lines[1:]:
        if line == previous + 1:
            previous = line
            continue
        ranges.append(str(start) if start == previous else f"{start}-{previous}")
        start = previous = line
    ranges.append(str(start) if start == previous else f"{start}-{previous}")
    return ranges


def _request_id(sample_id: str, variant: str, prepared: PreparedReview) -> str:
    material = canonical_json(
        {
            "sample_id": sample_id,
            "variant": variant,
            "preprocessed_sha256": prepared.preprocessed.sha256,
            "system_sha256": prepared.system_sha256,
            "user_sha256": prepared.user_sha256,
        }
    )
    return f"REQ-{sha256_bytes(material.encode('utf-8'))[:16]}"


def _request_snapshot(
    sample: ReviewSample,
    variant: RunVariant,
    prepared: PreparedReview,
) -> RequestSnapshot:
    return RequestSnapshot(
        request_id=_request_id(sample.sample_id, variant.name, prepared),
        sample_id=sample.sample_id,
        variant=variant.name,
        preprocess=variant.preprocess,
        preprocessor_version=prepared.preprocessed.version,
        prompt=variant.prompt,
        preprocessed_sha256=prepared.preprocessed.sha256,
        system_prompt_sha256=prepared.system_sha256,
        user_prompt_sha256=prepared.user_sha256,
        source_line_count=prepared.preprocessed.source_line_count,
        source_char_count=prepared.preprocessed.source_char_count,
        included_source_line_count=len(prepared.preprocessed.included_source_lines),
        excluded_source_line_ranges=_compact_ranges(
            prepared.preprocessed.excluded_source_lines
        ),
        prompt_char_count=prepared.prompt_char_count,
        prompt_byte_count=prepared.prompt_byte_count,
        preprocessor_metadata=prepared.preprocessed.metadata,
        truncated=prepared.truncated,
        directly_excluded=prepared.excluded,
        direct_exclusion_reason=prepared.exclusion_reason,
    )


def _selected_samples(
    config: ExperimentConfig,
    all_samples: list[ReviewSample],
) -> list[ReviewSample]:
    included_scopes = {scope.value for scope in config.evaluation_scopes}
    eligible = (
        [sample for sample in all_samples if sample.scope in included_scopes]
        if config.score_predictions
        else list(all_samples)
    )
    if not eligible:
        raise PreflightError("no samples are eligible for the configured evaluation scopes")
    if config.sample_selection == "length_stratified":
        selected: list[ReviewSample] = []
        for band in ("short", "medium", "long"):
            candidates = [
                sample
                for sample in eligible
                if sample.length_band == band
            ]
            if not candidates:
                raise PreflightError(
                    f"length-stratified smoke requires one eligible {band} sample"
                )
            selected.append(
                min(
                    candidates,
                    key=lambda sample: hashlib.sha256(
                        f"{config.sample_selection_seed}:{band}:"
                        f"{sample.sample_id}".encode("utf-8")
                    ).hexdigest(),
                )
            )
        eligible = selected
    elif config.sample_limit is not None:
        if len(eligible) < config.sample_limit:
            raise PreflightError(
                f"sample_limit={config.sample_limit}, but only {len(eligible)} "
                "eligible samples exist"
            )
        eligible = sorted(
            eligible,
            key=lambda sample: hashlib.sha256(
                f"{config.sample_selection_seed}:{sample.sample_id}".encode("utf-8")
            ).hexdigest(),
        )[: config.sample_limit]
    return sorted(eligible, key=lambda sample: sample.sample_id)


def _task_id(material: dict[str, object]) -> str:
    digest = sha256_bytes(canonical_json(material).encode("utf-8"))
    return f"TASK-{digest[:20]}"


def _schedule_entry(
    *,
    index: int,
    kind: str,
    variant: RunVariant,
    model_tag: str,
    sample: ReviewSample,
    repetition: int,
    request: RequestSnapshot,
    exclusion_reason: str | None,
    score_prediction: bool,
) -> ScheduleEntry:
    excluded = exclusion_reason is not None
    material = {
        "schedule_index": index,
        "kind": kind,
        "variant": variant.name,
        "model_slot": variant.model_slot,
        "sample_id": sample.sample_id,
        "repetition": repetition,
        "request_id": request.request_id,
    }
    return ScheduleEntry(
        index=index,
        task_id=_task_id(material),
        kind=kind,
        variant=variant.name,
        model_slot=variant.model_slot,
        model_tag=model_tag,
        sample_id=sample.sample_id,
        repetition=repetition,
        request_id=request.request_id,
        score_prediction=score_prediction,
        included_in_metrics=(
            kind == "measured" and score_prediction and not excluded
        ),
        excluded=excluded,
        exclusion_reason=exclusion_reason,
    )


def _context_exclusions(
    config: ExperimentConfig,
    samples: list[ReviewSample],
    prepared: dict[tuple[str, str], PreparedReview],
    token_exclusions: dict[tuple[str, str], str] | None = None,
) -> dict[tuple[str, str], str]:
    exclusions: dict[tuple[str, str], str] = {}
    for sample in samples:
        if token_exclusions is None:
            failures = {
                variant.name: prepared[
                    (variant.name, sample.sample_id)
                ].exclusion_reason
                for variant in config.variants
                if prepared[(variant.name, sample.sample_id)].excluded
            }
        else:
            failures = {
                variant.name: token_exclusions[
                    (variant.name, sample.sample_id)
                ]
                for variant in config.variants
                if (variant.name, sample.sample_id) in token_exclusions
            }
        if failures:
            if config.research_question == "PRIMARY":
                for variant_name, reason in failures.items():
                    exclusions[(variant_name, sample.sample_id)] = (
                        f"direct context exclusion: {reason}"
                    )
            else:
                reason = (
                    "paired context exclusion applied to every variant; "
                    + "; ".join(
                        f"{variant_name}: {failure}"
                        for variant_name, failure in failures.items()
                    )
                )
                for variant in config.variants:
                    exclusions[(variant.name, sample.sample_id)] = reason
    return exclusions


def _reconcile_census_eligibility(
    prepared: dict[tuple[str, str], PreparedReview],
    requests: dict[tuple[str, str], RequestSnapshot],
    token_exclusions: dict[tuple[str, str], str],
) -> tuple[
    dict[tuple[str, str], PreparedReview],
    dict[tuple[str, str], RequestSnapshot],
]:
    """Make validated token eligibility authoritative over coarse char guards."""

    if set(prepared) != set(requests):
        raise PreflightError("prepared reviews and request snapshots differ")
    unknown = set(token_exclusions) - set(prepared)
    if unknown:
        raise PreflightError(
            "token census exclusions contain unknown prepared requests"
        )
    reconciled_prepared: dict[tuple[str, str], PreparedReview] = {}
    reconciled_requests: dict[tuple[str, str], RequestSnapshot] = {}
    for key, review in prepared.items():
        reason = token_exclusions.get(key)
        excluded = reason is not None
        reconciled_prepared[key] = replace(
            review,
            excluded=excluded,
            exclusion_reason=reason,
        )
        reconciled_requests[key] = requests[key].model_copy(
            update={
                "directly_excluded": excluded,
                "direct_exclusion_reason": reason,
            }
        )
    return reconciled_prepared, reconciled_requests


def _validate_eligibility_coverage(
    config: ExperimentConfig,
    samples: list[ReviewSample],
    exclusions: dict[tuple[str, str], str],
) -> None:
    if not config.score_predictions:
        return
    eligible_by_variant = {
        variant.name: {
            sample.sample_id
            for sample in samples
            if (variant.name, sample.sample_id) not in exclusions
        }
        for variant in config.variants
    }
    insufficient = [
        variant
        for variant, sample_ids in eligible_by_variant.items()
        if len(sample_ids) < 2
    ]
    if insufficient:
        raise PreflightError(
            "token/context eligibility leaves fewer than two samples for: "
            + ", ".join(sorted(insufficient))
        )
    if config.research_question != "PRIMARY":
        common = set.intersection(*eligible_by_variant.values())
        if len(common) < 2:
            raise PreflightError(
                "paired token/context eligibility leaves fewer than two samples"
            )
        return
    assert config.analysis_views_path is not None
    views = load_primary_analysis_views(
        _resolve_repository_path(config.analysis_views_path)
    )
    for name, view in views.views.items():
        for contrast in view.contrasts:
            common = (
                eligible_by_variant[contrast.first]
                & eligible_by_variant[contrast.second]
            )
            if len(common) < 2:
                raise PreflightError(
                    f"{name}/{contrast.name} has fewer than two census-eligible "
                    "paired samples"
                )


def build_schedule(
    config: ExperimentConfig,
    samples: list[ReviewSample],
    requests: dict[tuple[str, str], RequestSnapshot],
    model_tags: dict[str, str],
    exclusions: dict[tuple[str, str], str],
) -> list[ScheduleEntry]:
    jobs: list[tuple[RunVariant, ReviewSample, int]] = []
    variants = list(config.variants)
    ordered_samples = list(samples)
    rng = random.Random(config.execution.order_seed)

    if config.execution.order == "sequential":
        jobs = [
            (variant, sample, repetition)
            for variant in variants
            for repetition in range(1, config.execution.repetitions + 1)
            for sample in ordered_samples
        ]
    elif config.execution.order == "randomized":
        jobs = [
            (variant, sample, repetition)
            for repetition in range(1, config.execution.repetitions + 1)
            for sample in ordered_samples
            for variant in variants
        ]
        rng.shuffle(jobs)
    else:
        rng.shuffle(variants)
        rng.shuffle(ordered_samples)
        original_sample_index = {
            sample.sample_id: index for index, sample in enumerate(ordered_samples)
        }
        for repetition in range(1, config.execution.repetitions + 1):
            repetition_samples = (
                ordered_samples[(repetition - 1) % len(ordered_samples) :]
                + ordered_samples[: (repetition - 1) % len(ordered_samples)]
            )
            for sample in repetition_samples:
                offset = (
                    original_sample_index[sample.sample_id] + repetition - 1
                ) % len(variants)
                rotated = variants[offset:] + variants[:offset]
                jobs.extend((variant, sample, repetition) for variant in rotated)

    schedule: list[ScheduleEntry] = []
    index = 1
    for variant in config.variants:
        candidates = [
            sample
            for sample in samples
            if (variant.name, sample.sample_id) not in exclusions
            and sample.length_band
            not in config.diagnostic_context_overflow_bands
        ]
        if config.execution.warmup_runs and not candidates:
            raise PreflightError(f"variant {variant.name} has no context-eligible warmup sample")
        for warmup_index in range(1, config.execution.warmup_runs + 1):
            sample = candidates[(warmup_index - 1) % len(candidates)]
            schedule.append(
                _schedule_entry(
                    index=index,
                    kind="warmup",
                    variant=variant,
                    model_tag=model_tags[variant.model_slot],
                    sample=sample,
                    repetition=0,
                    request=requests[(variant.name, sample.sample_id)],
                    exclusion_reason=None,
                    score_prediction=False,
                )
            )
            index += 1
    for variant, sample, repetition in jobs:
        schedule.append(
            _schedule_entry(
                index=index,
                kind="measured",
                variant=variant,
                model_tag=model_tags[variant.model_slot],
                sample=sample,
                repetition=repetition,
                request=requests[(variant.name, sample.sample_id)],
                exclusion_reason=exclusions.get(
                    (variant.name, sample.sample_id)
                ),
                score_prediction=config.score_predictions,
            )
        )
        index += 1
    return schedule


@dataclass(frozen=True)
class PreflightResult:
    online: bool
    config_path: Path
    config: ExperimentConfig
    all_samples: list[ReviewSample]
    selected_samples: list[ReviewSample]
    prepared: dict[tuple[str, str], PreparedReview]
    requests: list[RequestSnapshot]
    schedule: list[ScheduleEntry]
    model_tags: dict[str, str]
    missing_model_environment: tuple[str, ...]
    models: list[ModelSnapshot]
    git: GitSnapshot
    runtime: RuntimeSnapshot
    dataset: DatasetSnapshot
    contracts: ContractSnapshot
    config_source_sha256: str
    normalized_config_sha256: str
    schedule_sha256: str
    context_exclusions: dict[tuple[str, str], str]
    experiment_lock_version: str | None
    experiment_lock_status: str | None
    experiment_lock_sha256: str | None
    experiment_lock_unresolved: tuple[str, ...]
    token_census: TokenCensus | None
    token_census_path: Path | None
    token_census_sha256: str | None

    def report(self) -> dict[str, object]:
        return {
            "status": "valid",
            "online": self.online,
            "experiment": self.config.name,
            "research_question": self.config.research_question,
            "config": {
                "schema_version": self.config.schema_version,
                "source_sha256": self.config_source_sha256,
                "normalized_sha256": self.normalized_config_sha256,
                "decoding": self.config.decoding.model_dump(mode="json"),
                "context": self.config.context.model_dump(mode="json"),
                "experiment_lock_version": self.experiment_lock_version,
                "experiment_lock_status": self.experiment_lock_status,
                "experiment_lock_sha256": self.experiment_lock_sha256,
                "experiment_lock_unresolved": list(
                    self.experiment_lock_unresolved
                ),
            },
            "git": self.git.model_dump(mode="json"),
            "runtime": self.runtime.model_dump(mode="json"),
            "dataset": {
                "total_samples": self.dataset.total_sample_count,
                "selected_samples": self.dataset.selected_sample_count,
                "scope_counts": self.dataset.scope_counts,
                "context_excluded_samples": len(
                    {sample_id for _variant, sample_id in self.context_exclusions}
                ),
                "samples_path": self.dataset.samples_path,
                "samples_artifact_sha256": self.dataset.samples_artifact_sha256,
                "references_path": self.dataset.references_path,
                "references_artifact_sha256": (
                    self.dataset.references_artifact_sha256
                ),
                "selected_sample_ids": [
                    {
                        "sample_id": sample.sample_id,
                        "length_band": sample.length_band,
                    }
                    for sample in self.dataset.samples
                    if sample.selected
                ],
            },
            "models": [model.model_dump(mode="json") for model in self.models],
            "contracts": self.contracts.model_dump(mode="json"),
            "missing_model_environment": list(self.missing_model_environment),
            "execution": {
                "schedule_tasks": len(self.schedule),
                "warmup_tasks": sum(task.kind == "warmup" for task in self.schedule),
                "measured_tasks": sum(task.kind == "measured" for task in self.schedule),
                "excluded_measured_tasks": sum(
                    task.kind == "measured" and task.excluded for task in self.schedule
                ),
                "order": self.config.execution.order,
                "order_seed": self.config.execution.order_seed,
                "schedule_sha256": self.schedule_sha256,
                "context_eligible_requests": (
                    len(self.requests) - len(self.context_exclusions)
                    if self.token_census is not None
                    else None
                ),
                "context_excluded_requests": (
                    len(self.context_exclusions)
                    if self.token_census is not None
                    else None
                ),
            },
            "token_census": (
                {
                    "path": _display_path(self.token_census_path),
                    "sha256": self.token_census_sha256,
                    "schema_version": self.token_census.schema_version,
                    "source_git_commit_sha": self.token_census.git_commit_sha,
                    "input_budget_tokens": (
                        self.token_census.input_budget_tokens
                    ),
                    "total_entries": len(self.token_census.entries),
                }
                if self.token_census is not None
                and self.token_census_path is not None
                else None
            ),
            "context_exclusions": [
                {
                    "variant": variant,
                    "sample_id": sample_id,
                    "reason": reason,
                }
                for (variant, sample_id), reason in sorted(
                    self.context_exclusions.items()
                )
            ],
        }


def preflight_experiment(
    config_path: str | Path,
    *,
    online: bool,
    client: OllamaClient | None = None,
    allow_dirty: bool = False,
    environ: dict[str, str] | None = None,
) -> PreflightResult:
    path = _resolve_repository_path(config_path)
    config = load_experiment_config(path)
    if config.research_question == "PRIMARY":
        assert config.analysis_views_path is not None
        validate_primary_analysis_views(
            config,
            load_primary_analysis_views(
                _resolve_repository_path(config.analysis_views_path)
            ),
        )
    experiment_lock = None
    experiment_lock_sha = None
    experiment_lock_unresolved: tuple[str, ...] = ()
    if config.experiment_lock_path is not None:
        from .experiment_lock import (
            load_experiment_lock,
            verify_experiment_lock,
        )

        lock_path = _resolve_repository_path(config.experiment_lock_path)
        experiment_lock = load_experiment_lock(lock_path)
        experiment_lock_unresolved = verify_experiment_lock(
            experiment_lock,
            require_frozen=online,
        )
        experiment_lock_sha = sha256_file(lock_path)
        locked_config_paths = {
            (REPOSITORY_ROOT / artifact.path).resolve()
            for artifact in experiment_lock.static_artifacts
            if artifact.name.endswith("_config")
        }
        if path.resolve() not in locked_config_paths:
            raise PreflightError(
                "scored config is not one of the files pinned by experiment lock"
            )
    source_path = _resolve_repository_path(config.samples_path)
    if config.score_predictions:
        assert config.references_path is not None
        reference_path: Path | None = _resolve_repository_path(
            config.references_path
        )
        all_samples: list[ReviewSample] = load_samples(
            source_path,
            reference_path,
            scopes=(
                EvaluationScope.CORE,
                EvaluationScope.CONTEXT_STRESS,
                EvaluationScope.EXCLUDED,
            ),
        )
    else:
        reference_path = None
        all_samples = load_diagnostic_samples(source_path)
    if len(all_samples) != config.expected_sample_count:
        raise PreflightError(
            f"expected {config.expected_sample_count} source/reference pairs, "
            f"found {len(all_samples)}"
        )
    selected_samples = _selected_samples(config, all_samples)
    system_prompt_lines = SYSTEM_PROMPT_PATH.read_text(encoding="utf-8").splitlines()
    if (
        not system_prompt_lines
        or system_prompt_lines[0] != f"PROMPT VERSION: {config.prompt_version}"
    ):
        raise PreflightError(
            "system prompt version header does not match the experiment config"
        )

    preprocessed_cache: dict[tuple[str, str], PreprocessResult] = {}
    prepared: dict[tuple[str, str], PreparedReview] = {}
    request_lookup: dict[tuple[str, str], RequestSnapshot] = {}
    for variant in config.variants:
        for sample in selected_samples:
            preprocess_key = (sample.sample_id, variant.preprocess)
            if preprocess_key not in preprocessed_cache:
                preprocessed_cache[preprocess_key] = preprocess_code(
                    variant.preprocess, sample.code
                )
            review = prepare_review(
                sample.code,
                preprocess=variant.preprocess,
                prompt=variant.prompt,
                context_policy=config.context,
                preprocessed=preprocessed_cache[preprocess_key],
            )
            prepared[(variant.name, sample.sample_id)] = review
            request_lookup[(variant.name, sample.sample_id)] = _request_snapshot(
                sample, variant, review
            )
    model_tags, missing = config.model_slots.resolve(
        config.used_model_slots,
        environ=environ,
        require_resolved=online,
    )
    token_census = None
    token_census_path = None
    token_census_sha = None
    direct_token_exclusions: dict[tuple[str, str], str] | None = None
    if config.token_census_path is not None:
        token_census_path = _resolve_repository_path(config.token_census_path)
        if token_census_path.exists():
            token_census = load_token_census(token_census_path)
            token_census_sha = sha256_file(token_census_path)
            if not online:
                census_model_tags = {
                    model.slot: model.tag for model in token_census.models
                }
                for slot, tag in model_tags.items():
                    if MODEL_PLACEHOLDER.fullmatch(tag) is not None:
                        model_tags[slot] = census_model_tags[slot]
            if (
                token_census.format_schema_sha256
                != token_census_format_sha256()
            ):
                raise PreflightError(
                    "token census format schema differs from review contract"
                )
            if (
                token_census.final_context_length != config.decoding.num_ctx
                or token_census.final_output_tokens
                != config.decoding.num_predict
            ):
                raise PreflightError(
                    "token census context budget differs from config"
                )
            direct_token_exclusions = census_exclusions(
                token_census,
                config=config,
                config_source_sha256=sha256_file(path),
                requests=list(request_lookup.values()),
                prepared=prepared,
                model_tags=model_tags,
                primary_config_source_sha256=sha256_file(
                    REPOSITORY_ROOT / TOKEN_CENSUS_PRIMARY_CONFIG_PATH
                ),
            )
            prepared, request_lookup = _reconcile_census_eligibility(
                prepared,
                request_lookup,
                direct_token_exclusions,
            )
        elif online:
            raise PreflightError(
                f"scored preflight requires token census: {token_census_path}"
            )
    exclusions = _context_exclusions(
        config,
        selected_samples,
        prepared,
        direct_token_exclusions,
    )
    _validate_eligibility_coverage(config, selected_samples, exclusions)
    active_client = client or OllamaClient()
    models: list[ModelSnapshot] = []
    ollama_version = active_client.version() if online else "not-probed"
    runtime = runtime_snapshot(
        ollama_version,
        probe_accelerator=online,
        environ=environ,
    )
    if online:
        for slot in sorted(config.used_model_slots):
            model = active_client.inspect_model(model_tags[slot])
            if (
                model.context_length is not None
                and config.decoding.num_ctx > model.context_length
            ):
                raise PreflightError(
                    f"{slot} ({model.name}) exposes context_length="
                    f"{model.context_length}, below configured num_ctx="
                    f"{config.decoding.num_ctx}"
                )
            configured_tag = getattr(config.model_slots, slot)
            vram_total = runtime.accelerator_memory_total_bytes
            size_ratio = (
                model.size / vram_total
                if model.size is not None and vram_total is not None
                else None
            )
            fit_assessment = (
                "unknown"
                if size_ratio is None
                else "weights_exceed_vram"
                if size_ratio > 1.0
                else "weights_fit_kv_unknown"
            )
            models.append(
                ModelSnapshot(
                    slot=slot,
                    requested_tag=configured_tag,
                    resolved_tag=model.name,
                    digest=model.digest,
                    digest_exposed=model.digest is not None,
                    size_bytes=model.size,
                    modified_at=model.modified_at,
                    family=model.family,
                    parameter_size=model.parameter_size,
                    quantization_level=model.quantization_level,
                    model_context_length=model.context_length,
                    vram_fit_assessment=fit_assessment,
                    model_size_to_vram_ratio=size_ratio,
                )
            )
        exposed_digests = [model.digest for model in models if model.digest is not None]
        if len(exposed_digests) != len(set(exposed_digests)):
            raise PreflightError(
                "two configured model slots resolve to the same exposed model digest"
            )
        if token_census is not None:
            validate_census_models(
                token_census,
                ollama_version=ollama_version,
                models=models,
            )
    else:
        for slot in sorted(config.used_model_slots):
            configured_tag = getattr(config.model_slots, slot)
            models.append(
                ModelSnapshot(
                    slot=slot,
                    requested_tag=configured_tag,
                    resolved_tag=model_tags[slot],
                    digest=None,
                    digest_exposed=False,
                    size_bytes=None,
                    modified_at=None,
                    family=None,
                    parameter_size=None,
                    quantization_level=None,
                    model_context_length=None,
                    vram_fit_assessment="unknown",
                    model_size_to_vram_ratio=None,
                )
            )
    if online and experiment_lock is not None:
        from .experiment_lock import validate_frozen_environment

        validate_frozen_environment(
            experiment_lock,
            runtime=runtime,
            models=models,
        )

    git = git_snapshot()
    if online and git.dirty:
        if experiment_lock is not None:
            raise PreflightError(
                "scored inference requires a clean committed worktree; "
                "--allow-dirty is valid only for non-scored diagnostics"
            )
        if not allow_dirty:
            raise PreflightError(
                "tracked worktree is dirty; commit the experiment code/config or "
                "pass --allow-dirty for a non-final diagnostic run"
            )
    selected_ids = {sample.sample_id for sample in selected_samples}
    scope_counts = Counter(
        sample.scope for sample in all_samples
    )
    dataset = DatasetSnapshot(
        samples_path=_display_path(source_path),
        samples_artifact_sha256=sha256_path(source_path),
        references_path=(
            _display_path(reference_path) if reference_path is not None else None
        ),
        references_artifact_sha256=(
            sha256_path(reference_path) if reference_path is not None else None
        ),
        total_sample_count=len(all_samples),
        selected_sample_count=len(selected_samples),
        scope_counts=dict(sorted(scope_counts.items())),
        samples=[
            DatasetSampleSnapshot(
                sample_id=sample.sample_id,
                code_sha256=sample.code_sha256,
                reference_sha256=sample.reference_sha256,
                scope=sample.scope,
                length_band=sample.length_band,
                selected=sample.sample_id in selected_ids,
            )
            for sample in all_samples
        ],
    )
    contracts = ContractSnapshot(
        experiment_config_version=config.schema_version,
        prompt_version=config.prompt_version,
        system_prompt_sha256=sha256_file(SYSTEM_PROMPT_PATH),
        auxiliary_prompt_artifact_sha256=(
            few_shot_artifact_hashes()
            if any(variant.prompt == "few_shot" for variant in config.variants)
            else {}
        ),
        few_shot_exemplar_summary=(
            few_shot_artifact_summary()
            if any(variant.prompt == "few_shot" for variant in config.variants)
            else {}
        ),
        evaluator_version=config.evaluator_version,
        preprocessor_versions={
            name: PREPROCESSOR_VERSIONS[name]
            for name in sorted({variant.preprocess for variant in config.variants})
        },
        preprocessor_artifact_sha256=(
            {"pylint_config": sha256_file(PYLINT_CONFIG_PATH)}
            if any(
                variant.preprocess == "static_analysis"
                for variant in config.variants
            )
            else {}
        ),
        experiment_lock_version=(
            experiment_lock.experiment_version
            if experiment_lock is not None
            else None
        ),
        experiment_lock_sha256=experiment_lock_sha,
        token_census_schema_version=(
            token_census.schema_version if token_census is not None else None
        ),
        token_census_sha256=token_census_sha,
        token_census_source_git_commit_sha=(
            token_census.git_commit_sha if token_census is not None else None
        ),
        token_census_input_budget_tokens=(
            token_census.input_budget_tokens
            if token_census is not None
            else None
        ),
        token_census_entry_count=(
            len(token_census.entries) if token_census is not None else None
        ),
    )
    schedule = build_schedule(
        config,
        selected_samples,
        request_lookup,
        model_tags,
        exclusions,
    )
    schedule_sha = sha256_bytes(
        canonical_json([entry.model_dump(mode="json") for entry in schedule]).encode(
            "utf-8"
        )
    )
    normalized_config_sha = sha256_bytes(
        canonical_json(config.model_dump(mode="json")).encode("utf-8")
    )
    return PreflightResult(
        online=online,
        config_path=path,
        config=config,
        all_samples=all_samples,
        selected_samples=selected_samples,
        prepared=prepared,
        requests=list(request_lookup.values()),
        schedule=schedule,
        model_tags=model_tags,
        missing_model_environment=missing,
        models=models,
        git=git,
        runtime=runtime,
        dataset=dataset,
        contracts=contracts,
        config_source_sha256=sha256_file(path),
        normalized_config_sha256=normalized_config_sha,
        schedule_sha256=schedule_sha,
        context_exclusions=exclusions,
        experiment_lock_version=(
            experiment_lock.experiment_version
            if experiment_lock is not None
            else None
        ),
        experiment_lock_status=(
            experiment_lock.status if experiment_lock is not None else None
        ),
        experiment_lock_sha256=experiment_lock_sha,
        experiment_lock_unresolved=experiment_lock_unresolved,
        token_census=token_census,
        token_census_path=token_census_path,
        token_census_sha256=token_census_sha,
    )


def create_manifest(preflight: PreflightResult) -> RunManifest:
    if not preflight.online:
        raise ValueError("an immutable run manifest requires online model preflight")
    created_at = datetime.now(UTC)
    manifest_id = (
        f"RUN-{created_at.strftime('%Y%m%dT%H%M%SZ')}-"
        f"{preflight.normalized_config_sha256[:12]}"
    )
    return RunManifest(
        schema_version="run-manifest-v1.0.0",
        manifest_id=manifest_id,
        created_at=created_at,
        config_path=_display_path(preflight.config_path),
        config_source_sha256=preflight.config_source_sha256,
        normalized_config_sha256=preflight.normalized_config_sha256,
        config=preflight.config.model_dump(mode="json"),
        git=preflight.git,
        runtime=preflight.runtime,
        models=preflight.models,
        contracts=preflight.contracts,
        dataset=preflight.dataset,
        requests=preflight.requests,
        schedule=preflight.schedule,
        schedule_sha256=preflight.schedule_sha256,
    )


def assert_resume_compatible(
    manifest: RunManifest,
    preflight: PreflightResult,
) -> None:
    runtime_excludes = {
        "accelerator_memory_free_bytes",
        "hardware_probe_notes",
    }
    comparisons = {
        "config source": (
            manifest.config_source_sha256,
            preflight.config_source_sha256,
        ),
        "normalized config": (
            manifest.normalized_config_sha256,
            preflight.normalized_config_sha256,
        ),
        "git snapshot": (
            manifest.git.model_dump(mode="json"),
            preflight.git.model_dump(mode="json"),
        ),
        "runtime snapshot": (
            manifest.runtime.model_dump(mode="json", exclude=runtime_excludes),
            preflight.runtime.model_dump(mode="json", exclude=runtime_excludes),
        ),
        "model snapshots": (
            [model.model_dump(mode="json") for model in manifest.models],
            [model.model_dump(mode="json") for model in preflight.models],
        ),
        "contracts": (
            manifest.contracts.model_dump(mode="json"),
            preflight.contracts.model_dump(mode="json"),
        ),
        "dataset": (
            manifest.dataset.model_dump(mode="json"),
            preflight.dataset.model_dump(mode="json"),
        ),
        "schedule": (manifest.schedule_sha256, preflight.schedule_sha256),
        "prepared requests": (
            [request.model_dump(mode="json") for request in manifest.requests],
            [request.model_dump(mode="json") for request in preflight.requests],
        ),
    }
    mismatches = [name for name, values in comparisons.items() if values[0] != values[1]]
    if mismatches:
        raise PreflightError(
            "resume manifest does not match current inputs: " + ", ".join(mismatches)
        )
