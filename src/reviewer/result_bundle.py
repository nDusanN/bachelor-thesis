"""Strict, read-only verification for fetched canonical experiment bundles."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import tempfile
from collections import Counter
from contextlib import AbstractContextManager
from pathlib import Path, PurePosixPath
from typing import Any

from .artifacts import RunArtifactStore
from .preflight import sha256_bytes, sha256_file
from .schemas.census import TokenCensus
from .schemas.run import RunManifest, RunRecord, RunSummary


EXPECTED_RUNS = (
    "primary_matrix",
    "stability_subset",
    "ablation_context_reduction",
)
EXPECTED_RESEARCH_QUESTIONS = {
    "primary_matrix": "PRIMARY",
    "stability_subset": "STABILITY",
    "ablation_context_reduction": "ABLATION",
}
CANONICAL_PRIMARY_CENSUS = {
    "scheduled_tasks": 1206,
    "measured_slots": 1197,
    "included_measured_slots": 1081,
    "completed_measured_records": 978,
    "failed_measured_records": 103,
    "excluded_measured_records": 116,
    "warmup_slots": 9,
    "completed_warmups": 7,
    "failed_warmups": 2,
    "measured_failure_types": {
        "JSONDecodeError": 97,
        "PredictionSchemaError": 1,
        "SourceCoordinateError": 5,
    },
}
HASH_FILE = "SHA256SUMS"
SEAL_SCHEMA = "runpod-overnight-marker-v1.0.0"
RUNTIME_SCHEMA = "runpod-runtime-v1.0.0"
TOKEN_CENSUS_PATH = "data/dataset/token_census/token-census-v1.json"
LOCK_PATH = "experiments/experiment-lock-v1.json"
_DIGEST = re.compile(r"^[a-f0-9]{64}$")
_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def _read_object(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"{label} is unreadable: {path}") from error
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a JSON object: {path}")
    return value


def _relative_file_set(root: Path) -> dict[str, Path]:
    links = [path for path in root.rglob("*") if path.is_symlink()]
    if links:
        names = ", ".join(
            sorted(path.relative_to(root).as_posix() for path in links)
        )
        raise ValueError(f"symbolic links are forbidden in result bundles: {names}")
    return {
        path.relative_to(root).as_posix(): path
        for path in sorted(root.rglob("*"))
        if path.is_file()
        and path.name != HASH_FILE
        and "__pycache__" not in path.parts
    }


def verify_hash_manifest(root: Path) -> dict[str, Any]:
    """Verify the exact file set and every digest in ``SHA256SUMS``."""

    path = root / HASH_FILE
    if not path.is_file():
        raise FileNotFoundError(f"result hash manifest is missing: {path}")
    expected: dict[str, str] = {}
    for line_number, line in enumerate(
        path.read_text(encoding="utf-8").splitlines(),
        start=1,
    ):
        digest, separator, relative = line.partition("  ")
        relative_path = PurePosixPath(relative)
        if (
            not separator
            or _DIGEST.fullmatch(digest) is None
            or not relative
            or relative_path.is_absolute()
            or "." in relative_path.parts
            or ".." in relative_path.parts
            or relative_path.as_posix() != relative
        ):
            raise ValueError(
                f"invalid result hash-manifest line {line_number}: {line!r}"
            )
        if relative in expected:
            raise ValueError(f"duplicate result hash-manifest path: {relative}")
        expected[relative] = digest

    actual = _relative_file_set(root)
    if set(expected) != set(actual):
        missing = sorted(set(expected) - set(actual))
        extra = sorted(set(actual) - set(expected))
        raise ValueError(
            "result file set differs from SHA256SUMS; "
            f"missing={missing[:5]}, extra={extra[:5]}"
        )
    for relative, file_path in actual.items():
        if sha256_file(file_path) != expected[relative]:
            raise ValueError(f"result bundle hash mismatch: {relative}")
    return {
        "sha256sums_sha256": sha256_file(path),
        "hashed_file_count": len(expected),
    }


def _run_record_census(
    manifest: RunManifest,
    records: list[RunRecord],
) -> dict[str, Any]:
    measured = [
        record for record in records if record.task.kind == "measured"
    ]
    warmups = [record for record in records if record.task.kind == "warmup"]
    included = [
        record for record in measured if record.task.included_in_metrics
    ]
    completed = [record for record in included if record.status == "completed"]
    failed_included = [record for record in included if record.status == "failed"]
    excluded = [record for record in measured if record.status == "excluded"]
    unexpected_included = [
        record
        for record in included
        if record.status not in {"completed", "failed"}
    ]
    if unexpected_included:
        raise ValueError(
            f"{manifest.config['name']}: included measured tasks have invalid states"
        )
    if any(not record.task.excluded for record in excluded):
        raise ValueError(
            f"{manifest.config['name']}: excluded records lack excluded tasks"
        )

    failures = Counter(
        record.failure_type or "UnknownFailure"
        for record in records
        if record.status == "failed"
    )
    measured_failures = Counter(
        record.failure_type or "UnknownFailure" for record in failed_included
    )
    warmup_failures = Counter(
        record.failure_type or "UnknownFailure"
        for record in warmups
        if record.status == "failed"
    )
    unresolved = sum(
        len(record.evaluation.ambiguous_candidate_pairs)
        for record in completed
        if record.evaluation is not None
    )
    return {
        "scheduled_tasks": len(records),
        "measured_slots": len(measured),
        "included_measured_slots": len(included),
        "completed_measured_records": len(completed),
        "failed_measured_records": len(failed_included),
        "excluded_measured_records": len(excluded),
        "warmup_slots": len(warmups),
        "completed_warmups": sum(
            record.status == "warmup" for record in warmups
        ),
        "failed_warmups": sum(
            record.status == "failed" for record in warmups
        ),
        "failure_types": dict(sorted(failures.items())),
        "measured_failure_types": dict(sorted(measured_failures.items())),
        "warmup_failure_types": dict(sorted(warmup_failures.items())),
        "unresolved_candidate_pairs": unresolved,
    }


def verify_run_directory(path: Path) -> tuple[RunManifest, dict[str, Any]]:
    """Verify one immutable manifest/record/summary tree."""

    store = RunArtifactStore(path)
    manifest = store.load_manifest()
    expected_name = path.name
    if manifest.config.get("name") != expected_name:
        raise ValueError(
            f"{expected_name}: manifest experiment name differs from directory"
        )
    expected_question = EXPECTED_RESEARCH_QUESTIONS.get(expected_name)
    if (
        expected_question is not None
        and manifest.config.get("research_question") != expected_question
    ):
        raise ValueError(f"{expected_name}: unexpected research question")

    expected_paths = {f"{task.task_id}.json" for task in manifest.schedule}
    actual_paths = {
        record_path.name for record_path in store.records_dir.glob("*.json")
    }
    if expected_paths != actual_paths:
        raise ValueError(f"{expected_name}: record file set differs from manifest")
    records = store.ordered_records(manifest)
    if len(records) != len(manifest.schedule):
        raise ValueError(
            f"{expected_name}: expected {len(manifest.schedule)} records, "
            f"found {len(records)}"
        )
    for task, record in zip(manifest.schedule, records, strict=True):
        if record.manifest_id != manifest.manifest_id or record.task != task:
            raise ValueError(
                f"{expected_name}: task record differs from immutable manifest"
            )

    summary = RunSummary.model_validate_json(
        (path / "summary.json").read_text(encoding="utf-8")
    )
    census = _run_record_census(manifest, records)
    failed_total = sum(record.status == "failed" for record in records)
    if (
        summary.manifest_id != manifest.manifest_id
        or summary.scheduled_tasks != len(records)
        or summary.measured_tasks != census["measured_slots"]
        or summary.completed_measured_tasks
        != census["completed_measured_records"]
        or summary.warmup_tasks != census["completed_warmups"]
        or summary.diagnostic_tasks
        != sum(record.status == "diagnostic" for record in records)
        or summary.diagnostic_failure_tasks
        != sum(record.status == "diagnostic_failure" for record in records)
        or summary.capacity_overflow_tasks
        != sum(record.status == "capacity_overflow" for record in records)
        or summary.excluded_tasks != census["excluded_measured_records"]
        or summary.failed_tasks != failed_total
        or summary.unresolved_candidate_pairs
        != census["unresolved_candidate_pairs"]
    ):
        raise ValueError(f"{expected_name}: summary counts differ from records")
    if summary.final_metrics_ready and (
        failed_total
        or census["completed_measured_records"]
        != census["included_measured_slots"]
        or census["unresolved_candidate_pairs"]
    ):
        raise ValueError(
            f"{expected_name}: final_metrics_ready contradicts terminal records"
        )

    known_tasks = {task.task_id: task for task in manifest.schedule}
    seen_attempts: set[tuple[str, int]] = set()
    archived = store.archived_failed_records()
    for record in archived:
        key = (record.task.task_id, record.attempt_index)
        if (
            record.status != "failed"
            or record.manifest_id != manifest.manifest_id
            or known_tasks.get(record.task.task_id) != record.task
            or key in seen_attempts
        ):
            raise ValueError(f"{expected_name}: invalid archived failed attempt")
        seen_attempts.add(key)

    report = {
        "manifest_id": manifest.manifest_id,
        "manifest_sha256": sha256_file(store.manifest_path),
        "git_commit_sha": manifest.git.commit_sha,
        "config_source_sha256": manifest.config_source_sha256,
        "schedule_sha256": manifest.schedule_sha256,
        **census,
        "archived_failed_attempts": len(archived),
        "final_metrics_ready": summary.final_metrics_ready,
        "acquisition_complete": True,
        "quality_records_complete": (
            census["completed_measured_records"]
            == census["included_measured_slots"]
        ),
        "matching_complete": census["unresolved_candidate_pairs"] == 0,
        "started_at": min(record.started_at for record in records).isoformat(),
        "completed_at": max(record.completed_at for record in records).isoformat(),
    }
    return manifest, report


class FrozenBundleSnapshot(AbstractContextManager["FrozenBundleSnapshot"]):
    """Read files from a Git bundle without checking private files out to disk."""

    def __init__(self, bundle: Path):
        self.bundle = bundle.resolve()
        self._temporary: tempfile.TemporaryDirectory[str] | None = None
        self.repository: Path | None = None
        self.commit_sha: str | None = None

    @staticmethod
    def _git(
        *arguments: str,
        cwd: Path,
    ) -> subprocess.CompletedProcess[bytes]:
        environment = {
            **os.environ,
            "GIT_CONFIG_NOSYSTEM": "1",
            "LC_ALL": "C",
        }
        return subprocess.run(
            ["git", *arguments],
            cwd=cwd,
            check=True,
            capture_output=True,
            env=environment,
        )

    def __enter__(self) -> "FrozenBundleSnapshot":
        self._temporary = tempfile.TemporaryDirectory(prefix="thesis-frozen-bundle-")
        self.repository = Path(self._temporary.name) / "repository"
        self._git("init", "--quiet", str(self.repository), cwd=Path.cwd())
        try:
            self._git(
                "bundle",
                "verify",
                str(self.bundle),
                cwd=self.repository,
            )
            heads = self._git(
                "bundle",
                "list-heads",
                str(self.bundle),
                cwd=self.repository,
            ).stdout.decode("utf-8").splitlines()
        except subprocess.CalledProcessError as error:
            self.__exit__()
            raise ValueError("frozen Git bundle verification failed") from error
        commits = {
            fields[0]
            for line in heads
            if len(fields := line.split()) >= 2
            and re.fullmatch(r"[a-f0-9]{40,64}", fields[0])
        }
        if len(commits) != 1:
            self.__exit__()
            raise ValueError("frozen Git bundle must resolve to exactly one commit")
        self.commit_sha = commits.pop()
        try:
            self._git(
                "fetch",
                "--quiet",
                "--no-tags",
                str(self.bundle),
                self.commit_sha,
                cwd=self.repository,
            )
        except subprocess.CalledProcessError as error:
            self.__exit__()
            raise ValueError("frozen Git bundle objects are incomplete") from error
        return self

    def read_bytes(self, relative: str) -> bytes:
        if self.repository is None or self.commit_sha is None:
            raise RuntimeError("frozen bundle snapshot is not open")
        path = PurePosixPath(relative)
        if path.is_absolute() or "." in path.parts or ".." in path.parts:
            raise ValueError(f"unsafe frozen bundle path: {relative!r}")
        try:
            return self._git(
                "show",
                f"FETCH_HEAD:{path.as_posix()}",
                cwd=self.repository,
            ).stdout
        except subprocess.CalledProcessError as error:
            raise FileNotFoundError(
                f"frozen Git bundle lacks required path: {relative}"
            ) from error

    def contains_path(self, relative: str) -> bool:
        if self.repository is None:
            raise RuntimeError("frozen bundle snapshot is not open")
        path = PurePosixPath(relative)
        if path.is_absolute() or "." in path.parts or ".." in path.parts:
            raise ValueError(f"unsafe frozen bundle path: {relative!r}")
        names = self._git(
            "ls-tree",
            "-r",
            "--name-only",
            "FETCH_HEAD",
            "--",
            path.as_posix(),
            cwd=self.repository,
        ).stdout.decode("utf-8").splitlines()
        return path.as_posix() in names

    def __exit__(self, *exc_info: object) -> None:
        if self._temporary is not None:
            self._temporary.cleanup()
        self.repository = None
        self.commit_sha = None
        self._temporary = None


def _unresolved_paths(value: object) -> list[str]:
    unresolved: list[str] = []

    def inspect(item: object, path: str) -> None:
        if isinstance(item, str) and (
            item.startswith("UNRESOLVED_") or item.startswith("${")
        ):
            unresolved.append(path)
        elif isinstance(item, dict):
            for key, nested in item.items():
                inspect(nested, f"{path}.{key}")
        elif isinstance(item, list):
            for index, nested in enumerate(item):
                inspect(nested, f"{path}[{index}]")

    inspect(value, "lock")
    return unresolved


def _verify_frozen_source(
    fetch_root: Path,
    manifests: dict[str, RunManifest],
) -> dict[str, Any]:
    state = fetch_root / "state"
    bundle = state / "frozen-lock.bundle"
    bundle_hash_path = state / "frozen-lock.bundle.sha256"
    if not bundle.is_file() or not bundle_hash_path.is_file():
        raise FileNotFoundError("fetched frozen Git bundle or its hash is missing")
    hash_lines = bundle_hash_path.read_text(encoding="utf-8").splitlines()
    if len(hash_lines) != 1:
        raise ValueError("frozen Git bundle hash file must contain exactly one line")
    expected, separator, name = hash_lines[0].partition("  ")
    if (
        _DIGEST.fullmatch(expected) is None
        or not separator
        or name != bundle.name
    ):
        raise ValueError("frozen Git bundle hash file is malformed")
    actual = sha256_file(bundle)
    if actual != expected:
        raise ValueError("frozen Git bundle hash verification failed")

    with FrozenBundleSnapshot(bundle) as snapshot:
        assert snapshot.commit_sha is not None
        commits = {manifest.git.commit_sha for manifest in manifests.values()}
        if commits != {snapshot.commit_sha}:
            raise ValueError("run manifests do not point to the frozen bundle commit")
        lock_bytes = snapshot.read_bytes(LOCK_PATH)
        lock = json.loads(lock_bytes)
        if not isinstance(lock, dict) or lock.get("status") != "frozen":
            raise ValueError("frozen bundle does not contain a frozen experiment lock")
        unresolved = _unresolved_paths(lock)
        if unresolved:
            raise ValueError("frozen experiment lock contains unresolved values")
        lock_sha = sha256_bytes(lock_bytes)
        manifest_lock_hashes = {
            manifest.contracts.experiment_lock_sha256
            for manifest in manifests.values()
        }
        if manifest_lock_hashes != {lock_sha}:
            raise ValueError("frozen experiment lock differs from run manifests")

        static_artifacts = lock.get("static_artifacts")
        private_artifacts = lock.get("private_artifacts")
        if not isinstance(static_artifacts, list) or not isinstance(
            private_artifacts, list
        ):
            raise ValueError("frozen experiment lock artifact lists are invalid")
        verified_static = 0
        for artifact in static_artifacts:
            if not isinstance(artifact, dict):
                raise ValueError("invalid static artifact in frozen lock")
            relative = artifact.get("path")
            digest = artifact.get("sha256")
            if not isinstance(relative, str) or not isinstance(digest, str):
                raise ValueError("invalid static artifact contract")
            if sha256_bytes(snapshot.read_bytes(relative)) != digest:
                raise ValueError(f"frozen static artifact hash mismatch: {relative}")
            verified_static += 1
        private_contracts: dict[str, str] = {}
        for artifact in private_artifacts:
            if not isinstance(artifact, dict):
                raise ValueError("invalid private artifact in frozen lock")
            relative = artifact.get("path")
            digest = artifact.get("sha256")
            if not isinstance(relative, str) or not isinstance(digest, str):
                raise ValueError("invalid private artifact contract")
            if _DIGEST.fullmatch(digest) is None:
                raise ValueError("frozen private artifact digest is invalid")
            private_contracts[relative] = digest
            if snapshot.contains_path(relative):
                raise ValueError(
                    "frozen Git bundle unexpectedly embeds a private artifact"
                )
        for name, manifest in manifests.items():
            def locked_digest(path: str | None) -> str | None:
                if path is None:
                    return None
                exact = private_contracts.get(path)
                if exact is not None:
                    return exact
                matches = [
                    digest
                    for relative, digest in private_contracts.items()
                    if path.endswith(f"/{relative}")
                ]
                if len(matches) > 1:
                    raise ValueError("ambiguous relocated private artifact path")
                return matches[0] if matches else None

            samples_digest = locked_digest(manifest.dataset.samples_path)
            references_digest = (
                locked_digest(manifest.dataset.references_path)
                if manifest.dataset.references_path is not None
                else None
            )
            if (
                samples_digest != manifest.dataset.samples_artifact_sha256
                or references_digest
                != manifest.dataset.references_artifact_sha256
            ):
                raise ValueError(
                    f"{name}: private dataset contracts differ from frozen lock"
                )
        for name, manifest in manifests.items():
            config_bytes = snapshot.read_bytes(manifest.config_path)
            if sha256_bytes(config_bytes) != manifest.config_source_sha256:
                raise ValueError(f"{name}: frozen config differs from manifest")

    commit_path = state / "frozen-lock-commit.txt"
    if commit_path.exists():
        recorded_commit = commit_path.read_text(encoding="utf-8").strip()
        if recorded_commit != next(iter(commits)):
            raise ValueError("frozen-lock commit marker differs from Git bundle")
    else:
        recorded_commit = None
    return {
        "bundle_sha256": actual,
        "bundle_hash_manifest_sha256": sha256_file(bundle_hash_path),
        "commit_sha": next(iter(commits)),
        "lock_sha256": lock_sha,
        "static_artifact_count": verified_static,
        "private_artifact_contract_count": len(private_contracts),
        "private_artifact_bytes_exposed": False,
        "commit_marker_present": recorded_commit is not None,
    }


def _stable_runtime_projection(runtime: dict[str, Any]) -> dict[str, Any]:
    return {
        key: runtime.get(key)
        for key in (
            "execution_environment_id",
            "cloud_provider",
            "cloud_region",
            "cloud_vm_sku",
            "cloud_purchase_model",
            "cloud_hourly_cost_usd",
            "python_version",
            "python_implementation",
            "operating_system",
            "machine",
            "processor",
            "logical_cpu_count",
            "memory_bytes",
            "accelerator",
            "accelerator_driver_version",
            "accelerator_fingerprint_sha256",
            "accelerator_memory_total_bytes",
            "cuda_version",
            "container_image_ref",
            "container_template_id",
            "network_volume_id",
            "ollama_version",
            "ollama_installer_sha256",
            "package_versions",
        )
    }


def _verify_runtime(
    fetch_root: Path,
    manifests: dict[str, RunManifest],
) -> dict[str, Any]:
    path = fetch_root / "runtime-manifest.json"
    runtime = _read_object(path, "RunPod runtime manifest")
    if runtime.get("schema_version") != RUNTIME_SCHEMA:
        raise ValueError("unexpected RunPod runtime schema")
    projections = {
        json.dumps(
            _stable_runtime_projection(manifest.runtime.model_dump(mode="json")),
            sort_keys=True,
        )
        for manifest in manifests.values()
    }
    if len(projections) != 1:
        raise ValueError("run manifests were not captured on one stable runtime")
    run_runtime = json.loads(next(iter(projections)))
    gpu = runtime.get("gpu")
    packages = runtime.get("python_package_versions")
    if not isinstance(gpu, dict) or not isinstance(packages, dict):
        raise ValueError("RunPod runtime manifest lacks GPU or package metadata")
    expected = {
        "execution_environment_id": runtime.get("execution_environment_id"),
        "cloud_provider": runtime.get("cloud_provider"),
        "cloud_region": runtime.get("data_center_id"),
        "cloud_vm_sku": "NVIDIA_GeForce_RTX_4090",
        "cloud_purchase_model": "secure-on-demand",
        "cloud_hourly_cost_usd": runtime.get("hourly_cost_usd"),
        "python_version": runtime.get("python_version"),
        "memory_bytes": runtime.get("memory_total_bytes"),
        "accelerator": gpu.get("name"),
        "accelerator_driver_version": gpu.get("driver_version"),
        "accelerator_fingerprint_sha256": gpu.get("fingerprint_sha256"),
        "accelerator_memory_total_bytes": (
            gpu.get("memory_total_mib") * 1024 * 1024
            if isinstance(gpu.get("memory_total_mib"), int)
            else None
        ),
        "cuda_version": runtime.get("cuda_version"),
        "container_image_ref": runtime.get("container_image_ref"),
        "container_template_id": runtime.get("container_template_id"),
        "network_volume_id": runtime.get("network_volume_id"),
        "ollama_version": runtime.get("ollama_version"),
        "ollama_installer_sha256": runtime.get("ollama_installer_sha256"),
        "package_versions": packages,
    }
    for key, value in expected.items():
        if run_runtime.get(key) != value:
            raise ValueError(f"runtime manifest differs from run manifests: {key}")
    return {
        "runtime_manifest_sha256": sha256_file(path),
        "execution_environment_id": runtime["execution_environment_id"],
        "gpu": gpu.get("name"),
        "gpu_memory_total_mib": gpu.get("memory_total_mib"),
        "driver_version": gpu.get("driver_version"),
        "cuda_version": runtime.get("cuda_version"),
        "python_version": runtime.get("python_version"),
        "ollama_version": runtime.get("ollama_version"),
        "container_image_ref": runtime.get("container_image_ref"),
    }


def _variant_model_slots(manifest: RunManifest) -> dict[str, str]:
    variants = manifest.config.get("variants")
    if not isinstance(variants, list):
        raise ValueError(f"{manifest.config['name']}: variants are missing")
    output: dict[str, str] = {}
    for variant in variants:
        if not isinstance(variant, dict):
            raise ValueError(f"{manifest.config['name']}: invalid variant")
        name = variant.get("name")
        slot = variant.get("model_slot")
        if not isinstance(name, str) or not isinstance(slot, str):
            raise ValueError(f"{manifest.config['name']}: invalid variant identity")
        output[name] = slot
    return output


def _verify_token_census(
    fetch_root: Path,
    manifests: dict[str, RunManifest],
    frozen: dict[str, Any],
) -> dict[str, Any]:
    path = fetch_root / "frozen-token-census.json"
    census = TokenCensus.model_validate_json(path.read_text(encoding="utf-8"))
    digest = sha256_file(path)
    contract_hashes = {
        manifest.contracts.token_census_sha256 for manifest in manifests.values()
    }
    if contract_hashes != {digest}:
        raise ValueError("returned token census differs from run manifests")
    entry_counts = {
        manifest.contracts.token_census_entry_count
        for manifest in manifests.values()
    }
    if entry_counts != {len(census.entries)}:
        raise ValueError("token census entry count differs from run manifests")
    source_commits = {
        manifest.contracts.token_census_source_git_commit_sha
        for manifest in manifests.values()
    }
    if source_commits != {census.git_commit_sha}:
        raise ValueError("token census source commit differs from run manifests")

    frozen_bundle = fetch_root / "state/frozen-lock.bundle"
    with FrozenBundleSnapshot(frozen_bundle) as snapshot:
        lock = json.loads(snapshot.read_bytes(LOCK_PATH))
        census_artifacts = [
            artifact
            for artifact in lock["private_artifacts"]
            if artifact.get("path") == TOKEN_CENSUS_PATH
        ]
        if len(census_artifacts) != 1 or census_artifacts[0].get("sha256") != digest:
            raise ValueError("token census differs from frozen experiment lock")

    census_models = {
        model.slot: (
            model.tag,
            model.digest,
            model.quantization,
            model.advertised_context_length,
        )
        for model in census.models
    }
    for name, manifest in manifests.items():
        run_models = {
            model.slot: (
                model.resolved_tag,
                model.digest,
                model.quantization_level,
                model.model_context_length,
            )
            for model in manifest.models
        }
        required_slots = set(_variant_model_slots(manifest).values())
        if set(run_models) != required_slots or any(
            run_models[slot] != census_models.get(slot) for slot in required_slots
        ):
            raise ValueError(f"{name}: model facts differ from token census")

    entries_by_experiment = {
        experiment: {
            entry.request_id: entry
            for entry in census.entries
            if entry.experiment == experiment
        }
        for experiment in ("primary_matrix", "ablation_context_reduction")
    }
    for name in ("primary_matrix", "ablation_context_reduction"):
        manifest = manifests.get(name)
        if manifest is None:
            continue
        slots = _variant_model_slots(manifest)
        observed = entries_by_experiment[name]
        if {request.request_id for request in manifest.requests} != set(observed):
            raise ValueError(f"{name}: request set differs from token census")
        for request in manifest.requests:
            entry = observed[request.request_id]
            if (
                entry.config_source_sha256 != manifest.config_source_sha256
                or entry.sample_id != request.sample_id
                or entry.variant != request.variant
                or entry.model_slot != slots[request.variant]
                or entry.system_prompt_sha256 != request.system_prompt_sha256
                or entry.user_prompt_sha256 != request.user_prompt_sha256
            ):
                raise ValueError(f"{name}: request identity differs from token census")

    stability = manifests.get("stability_subset")
    primary = manifests.get("primary_matrix")
    if stability is not None:
        if primary is None:
            raise ValueError("stability verification requires the primary manifest")
        primary_baselines = {
            (entry.sample_id, entry.model_slot): entry
            for entry in census.entries
            if entry.experiment == "primary_matrix"
            and entry.variant == f"{entry.model_slot}_baseline"
        }
        slots = _variant_model_slots(stability)
        for request in stability.requests:
            slot = slots[request.variant]
            entry = primary_baselines.get((request.sample_id, slot))
            if entry is None or (
                entry.model_tag
                != next(
                    model.resolved_tag
                    for model in stability.models
                    if model.slot == slot
                )
                or entry.system_prompt_sha256 != request.system_prompt_sha256
                or entry.user_prompt_sha256 != request.user_prompt_sha256
            ):
                raise ValueError(
                    "stability request differs from primary baseline census"
                )

    by_experiment = Counter(entry.experiment for entry in census.entries)
    return {
        "token_census_sha256": digest,
        "source_git_commit_sha": census.git_commit_sha,
        "entry_count": len(census.entries),
        "entry_count_by_experiment": dict(sorted(by_experiment.items())),
        "input_budget_tokens": census.input_budget_tokens,
        "frozen_lock_sha256": frozen["lock_sha256"],
    }


def _verify_seal_and_terminal(
    fetch_root: Path,
    expected_run_id: str,
    run_reports: dict[str, dict[str, Any]],
    *,
    require_terminal: bool,
) -> dict[str, Any]:
    seal_path = fetch_root / "runs/seal.json"
    seal = _read_object(seal_path, "run seal")
    expected_status = (
        "complete"
        if set(run_reports) == set(EXPECTED_RUNS)
        and all(
            report["final_metrics_ready"]
            and not report["failure_types"]
            for report in run_reports.values()
        )
        else "failed"
    )
    if (
        seal.get("schema_version") != SEAL_SCHEMA
        or seal.get("run_id") != expected_run_id
        or seal.get("status") != expected_status
        or not isinstance(seal.get("updated_at"), str)
    ):
        raise ValueError("run seal differs from verified terminal record state")

    candidates = (
        fetch_root / "state/terminal.json",
        fetch_root / "terminal.json",
    )
    terminal_path = next((path for path in candidates if path.is_file()), None)
    if terminal_path is None:
        if require_terminal:
            raise FileNotFoundError(
                "watcher-visible terminal.json was not included in the fetch"
            )
        return {
            "seal_sha256": sha256_file(seal_path),
            "sealed_status": expected_status,
            "terminal_marker_present": False,
        }
    terminal = _read_object(terminal_path, "terminal marker")
    if (
        terminal.get("schema_version") != SEAL_SCHEMA
        or terminal.get("run_id") != expected_run_id
        or terminal.get("status") != expected_status
        or not isinstance(terminal.get("updated_at"), str)
        or terminal["updated_at"] < seal["updated_at"]
    ):
        raise ValueError("terminal marker differs from the verified run seal")
    return {
        "seal_sha256": sha256_file(seal_path),
        "sealed_status": expected_status,
        "terminal_marker_present": True,
        "terminal_sha256": sha256_file(terminal_path),
    }


def verify_fetched_bundle(
    fetch_root: str | Path,
    *,
    expected_run_id: str,
    require_terminal: bool = True,
    expected_sha256sums_sha256: str | None = None,
) -> dict[str, Any]:
    """Verify a fetched canonical result root without mutating any artifact."""

    root = Path(fetch_root).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"fetched result root does not exist: {root}")
    if _RUN_ID.fullmatch(expected_run_id) is None:
        raise ValueError("expected run ID contains unsupported characters")
    if expected_run_id == "final-20260831":
        raise ValueError("the immutable failed old-GPU run is not canonical")
    runs_root = root / "runs"
    if not runs_root.is_dir():
        raise FileNotFoundError("fetched result root lacks its runs directory")

    hash_report = verify_hash_manifest(runs_root)
    if (
        expected_sha256sums_sha256 is not None
        and hash_report["sha256sums_sha256"] != expected_sha256sums_sha256
    ):
        raise ValueError("SHA256SUMS digest differs from the externally pinned value")

    present_runs = [
        name for name in EXPECTED_RUNS if (runs_root / name).is_dir()
    ]
    if "primary_matrix" not in present_runs:
        raise FileNotFoundError("canonical bundle lacks primary_matrix")
    unexpected_directories = {
        path.name
        for path in runs_root.iterdir()
        if path.is_dir() and path.name not in {*EXPECTED_RUNS, "logs"}
    }
    if unexpected_directories:
        raise ValueError(
            "unexpected run directories could mix acquisitions: "
            + ", ".join(sorted(unexpected_directories))
        )

    manifests: dict[str, RunManifest] = {}
    run_reports: dict[str, dict[str, Any]] = {}
    for name in present_runs:
        manifest, report = verify_run_directory(runs_root / name)
        manifests[name] = manifest
        run_reports[name] = report
    if expected_run_id == "final-20260831-r2":
        primary = run_reports["primary_matrix"]
        differences = {
            key: (primary.get(key), expected)
            for key, expected in CANONICAL_PRIMARY_CENSUS.items()
            if primary.get(key) != expected
        }
        if differences:
            raise ValueError(
                "canonical primary census differs from the independently "
                f"recorded acquisition facts: {differences}"
            )

    frozen = _verify_frozen_source(root, manifests)
    runtime = _verify_runtime(root, manifests)
    census = _verify_token_census(root, manifests, frozen)
    terminal = _verify_seal_and_terminal(
        root,
        expected_run_id,
        run_reports,
        require_terminal=require_terminal,
    )
    missing_runs = [name for name in EXPECTED_RUNS if name not in present_runs]
    return {
        "schema_version": "fetched-result-verification-v1.0.0",
        "run_id": expected_run_id,
        "canonical_identity": {
            "run_id": expected_run_id,
            "sha256sums_sha256": hash_report["sha256sums_sha256"],
            "frozen_commit_sha": frozen["commit_sha"],
            "frozen_bundle_sha256": frozen["bundle_sha256"],
            "manifest_ids": {
                name: report["manifest_id"]
                for name, report in sorted(run_reports.items())
            },
        },
        "hash_tree": hash_report,
        "seal": terminal,
        "frozen_source": frozen,
        "runtime": runtime,
        "token_census": census,
        "runs": dict(sorted(run_reports.items())),
        "present_runs": present_runs,
        "missing_runs": missing_runs,
        "primary_acquisition_complete": run_reports[
            "primary_matrix"
        ]["acquisition_complete"],
        "all_present_acquisitions_complete": all(
            report["acquisition_complete"] for report in run_reports.values()
        ),
    }
