#!/usr/bin/env python3
"""Verify completed immutable overnight output trees and write return-sync hashes."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPOSITORY_ROOT))

from src.reviewer.artifacts import RunArtifactStore  # noqa: E402
from src.reviewer.schemas.run import RunSummary  # noqa: E402


EXPECTED_RUNS = (
    "primary_matrix",
    "stability_subset",
    "ablation_context_reduction",
)
HASH_FILE = "SHA256SUMS"
SEAL_SCHEMA = "runpod-overnight-marker-v1.0.0"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def files_to_hash(root: Path) -> list[Path]:
    symbolic_links = [path for path in root.rglob("*") if path.is_symlink()]
    if symbolic_links:
        raise ValueError(
            "symbolic links are forbidden in output trees: "
            + ", ".join(str(path.relative_to(root)) for path in symbolic_links)
        )
    return sorted(
        path
        for path in root.rglob("*")
        if path.is_file()
        and path.name != HASH_FILE
        and not path.is_symlink()
        and "__pycache__" not in path.parts
    )


def write_hashes(root: Path) -> None:
    lines = [
        f"{sha256_file(path)}  {path.relative_to(root).as_posix()}\n"
        for path in files_to_hash(root)
    ]
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=".SHA256SUMS.",
        suffix=".tmp",
        dir=root,
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.writelines(lines)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, root / HASH_FILE)
        directory = os.open(root, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        temporary.unlink(missing_ok=True)


def verify_hashes(root: Path) -> None:
    path = root / HASH_FILE
    if not path.is_file():
        raise FileNotFoundError(f"return-sync hash manifest is missing: {path}")
    expected: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        digest, separator, relative = line.partition("  ")
        if (
            not separator
            or len(digest) != 64
            or relative.startswith("/")
            or ".." in Path(relative).parts
        ):
            raise ValueError(f"invalid hash-manifest line: {line!r}")
        if relative in expected:
            raise ValueError(f"duplicate hash-manifest path: {relative}")
        expected[relative] = digest
    actual_paths = {
        candidate.relative_to(root).as_posix(): candidate
        for candidate in files_to_hash(root)
    }
    if set(expected) != set(actual_paths):
        raise ValueError("output file set differs from return-sync hash manifest")
    for relative, candidate in actual_paths.items():
        if sha256_file(candidate) != expected[relative]:
            raise ValueError(f"output hash mismatch: {relative}")


def verify_run(path: Path) -> tuple[int, bool]:
    store = RunArtifactStore(path)
    manifest = store.load_manifest()
    records = store.ordered_records(manifest)
    expected_record_paths = {
        f"{task.task_id}.json" for task in manifest.schedule
    }
    actual_record_paths = {
        record_path.name for record_path in store.records_dir.glob("*.json")
    }
    if actual_record_paths != expected_record_paths:
        raise ValueError(f"{path.name}: record file set differs from manifest")
    if len(records) != len(manifest.schedule):
        raise ValueError(
            f"{path.name}: expected {len(manifest.schedule)} records, found {len(records)}"
        )
    for task, record in zip(manifest.schedule, records, strict=True):
        if record.manifest_id != manifest.manifest_id or record.task != task:
            raise ValueError(
                f"{path.name}: task record differs from immutable manifest"
            )
    summary_path = path / "summary.json"
    summary = RunSummary.model_validate_json(
        summary_path.read_text(encoding="utf-8")
    )
    failed = sum(record.status == "failed" for record in records)
    completed_measured = sum(
        record.status == "completed" and record.task.included_in_metrics
        for record in records
    )
    if (
        summary.manifest_id != manifest.manifest_id
        or summary.scheduled_tasks != len(manifest.schedule)
        or summary.failed_tasks != failed
        or summary.completed_measured_tasks != completed_measured
        or summary.measured_tasks
        != sum(task.kind == "measured" for task in manifest.schedule)
        or summary.warmup_tasks
        != sum(record.status == "warmup" for record in records)
        or summary.diagnostic_tasks
        != sum(record.status == "diagnostic" for record in records)
        or summary.diagnostic_failure_tasks
        != sum(record.status == "diagnostic_failure" for record in records)
        or summary.capacity_overflow_tasks
        != sum(record.status == "capacity_overflow" for record in records)
        or summary.excluded_tasks
        != sum(record.status == "excluded" for record in records)
    ):
        raise ValueError(f"{path.name}: summary counts differ from task records")
    if summary.final_metrics_ready and failed:
        raise ValueError(f"{path.name}: failed tasks cannot be final-metrics-ready")
    known_tasks = {task.task_id: task for task in manifest.schedule}
    seen_attempts: set[tuple[str, int]] = set()
    for archived in store.archived_failed_records():
        key = (archived.task.task_id, archived.attempt_index)
        if (
            archived.status != "failed"
            or archived.manifest_id != manifest.manifest_id
            or known_tasks.get(archived.task.task_id) != archived.task
            or key in seen_attempts
        ):
            raise ValueError(f"{path.name}: invalid archived failed attempt")
        seen_attempts.add(key)
    return failed, summary.final_metrics_ready


def verify_seal(
    root: Path,
    expected_status: str,
    expected_run_id: str,
) -> None:
    """Require the run-local marker that was included before SHA publication."""

    seal_path = root / "seal.json"
    seal = json.loads(seal_path.read_text(encoding="utf-8"))
    if not isinstance(seal, dict):
        raise ValueError("run seal must be a JSON object")
    if (
        seal.get("schema_version") != SEAL_SCHEMA
        or seal.get("run_id") != expected_run_id
        or seal.get("status") != expected_status
        or not isinstance(seal.get("updated_at"), str)
    ):
        raise ValueError("run seal differs from the completed output state")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs-root", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write-hashes", action="store_true")
    mode.add_argument("--structure-only", action="store_true")
    parser.add_argument("--expected-run-id")
    args = parser.parse_args()
    root = args.runs_root.resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"overnight run root does not exist: {root}")
    missing = [name for name in EXPECTED_RUNS if not (root / name).is_dir()]
    if missing:
        raise FileNotFoundError(f"missing run directories: {', '.join(missing)}")

    total_failed = 0
    all_final = True
    for name in EXPECTED_RUNS:
        failed, final = verify_run(root / name)
        total_failed += failed
        all_final = all_final and final
        print(f"{name}: complete; failed_tasks={failed}; final_metrics_ready={final}")

    if not args.structure_only:
        verify_seal(
            root,
            "complete" if total_failed == 0 and all_final else "failed",
            args.expected_run_id or root.name,
        )
    if args.write_hashes:
        write_hashes(root)
        print(f"wrote {root / HASH_FILE}")
    elif not args.structure_only:
        verify_hashes(root)
        print(f"verified {root / HASH_FILE}")

    if total_failed or not all_final:
        print(
            "outputs are structurally complete but non-final; failures remain "
            "preserved and/or candidate pairs remain unresolved",
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError) as error:
        print(f"{type(error).__name__}: {error}", file=sys.stderr)
        raise SystemExit(1) from error
