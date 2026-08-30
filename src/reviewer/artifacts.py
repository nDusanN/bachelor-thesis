"""Atomic, resumable storage for manifests and per-task run records."""

from __future__ import annotations

import csv
import json
import os
import re
import tempfile
from collections.abc import Iterable, Sequence
from pathlib import Path

from .schemas.run import RunManifest, RunRecord


def canonical_json(value: object) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )


def _sync_directory(path: Path) -> None:
    if os.name == "nt":
        return
    flags = getattr(os, "O_DIRECTORY", 0) | os.O_RDONLY
    try:
        descriptor = os.open(path, flags)
    except OSError:
        return
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def atomic_write_bytes(
    path: Path,
    content: bytes,
    *,
    exclusive: bool = False,
    mode: int = 0o600,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
    )
    temporary_path = Path(temporary_name)
    supports_fchmod = hasattr(os, "fchmod")
    try:
        if supports_fchmod:
            os.fchmod(descriptor, mode)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        if exclusive:
            try:
                os.link(temporary_path, path)
            except FileExistsError:
                raise FileExistsError(f"immutable artifact already exists: {path}") from None
            temporary_path.unlink()
        else:
            os.replace(temporary_path, path)
        if not supports_fchmod:
            os.chmod(path, mode)
        _sync_directory(path.parent)
    finally:
        if temporary_path.exists():
            os.chmod(temporary_path, 0o600)
            temporary_path.unlink()


def atomic_write_text(
    path: Path,
    content: str,
    *,
    exclusive: bool = False,
    mode: int = 0o600,
) -> None:
    atomic_write_bytes(
        path,
        content.encode("utf-8"),
        exclusive=exclusive,
        mode=mode,
    )


def atomic_write_json(
    path: Path,
    value: object,
    *,
    exclusive: bool = False,
    mode: int = 0o600,
) -> None:
    atomic_write_text(
        path,
        json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        exclusive=exclusive,
        mode=mode,
    )


class RunArtifactStore:
    def __init__(self, run_dir: str | Path):
        self.run_dir = Path(run_dir)
        self.manifest_path = self.run_dir / "manifest.json"
        self.records_dir = self.run_dir / "records"
        self.attempts_dir = self.run_dir / "failed_attempts"

    def create_manifest(self, manifest: RunManifest) -> None:
        atomic_write_text(
            self.manifest_path,
            manifest.model_dump_json(indent=2) + "\n",
            exclusive=True,
            mode=0o444,
        )

    def load_manifest(self) -> RunManifest:
        try:
            return RunManifest.model_validate_json(
                self.manifest_path.read_text(encoding="utf-8")
            )
        except OSError as error:
            raise FileNotFoundError(
                f"run manifest does not exist: {self.manifest_path}"
            ) from error

    def record_path(self, task_id: str) -> Path:
        return self.records_dir / f"{task_id}.json"

    def load_record(self, task_id: str) -> RunRecord | None:
        path = self.record_path(task_id)
        if not path.exists():
            return None
        return RunRecord.model_validate_json(path.read_text(encoding="utf-8"))

    def write_record(self, record: RunRecord) -> None:
        atomic_write_text(
            self.record_path(record.task.task_id),
            record.model_dump_json(indent=2) + "\n",
            exclusive=True,
        )

    def archive_failed_record(self, record: RunRecord) -> None:
        if record.status != "failed":
            raise ValueError("only failed records may be archived for an explicit retry")
        source = self.record_path(record.task.task_id)
        self.attempts_dir.mkdir(parents=True, exist_ok=True)
        destination = self.attempts_dir / (
            f"{record.task.task_id}.attempt-{record.attempt_index}.json"
        )
        if destination.exists():
            raise FileExistsError(f"archived attempt already exists: {destination}")
        os.replace(source, destination)
        _sync_directory(self.records_dir)
        _sync_directory(self.attempts_dir)

    def next_attempt_index(self, task_id: str) -> int:
        pattern = re.compile(
            rf"^{re.escape(task_id)}\.attempt-(?P<index>[0-9]+)\.json$"
        )
        archived = [
            int(match.group("index"))
            for path in self.attempts_dir.glob(f"{task_id}.attempt-*.json")
            if (match := pattern.fullmatch(path.name)) is not None
        ]
        return max(archived, default=0) + 1

    def ordered_records(self, manifest: RunManifest) -> list[RunRecord]:
        records: list[RunRecord] = []
        for task in manifest.schedule:
            record = self.load_record(task.task_id)
            if record is not None:
                records.append(record)
        return records

    def archived_failed_records(self) -> list[RunRecord]:
        if not self.attempts_dir.exists():
            return []
        return [
            RunRecord.model_validate_json(path.read_text(encoding="utf-8"))
            for path in sorted(self.attempts_dir.glob("TASK-*.attempt-*.json"))
        ]

    def write_jsonl_checkpoint(self, records: Iterable[RunRecord]) -> None:
        content = "".join(
            canonical_json(record.model_dump(mode="json")) + "\n" for record in records
        )
        atomic_write_text(self.run_dir / "records.jsonl", content)

    def write_csv_checkpoint(
        self,
        columns: Sequence[str],
        rows: Iterable[dict[str, object]],
    ) -> None:
        self.run_dir.mkdir(parents=True, exist_ok=True)
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=".metrics.",
            suffix=".csv.tmp",
            dir=self.run_dir,
        )
        temporary_path = Path(temporary_name)
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=columns)
                writer.writeheader()
                writer.writerows(rows)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary_path, self.run_dir / "metrics.csv")
            _sync_directory(self.run_dir)
        finally:
            temporary_path.unlink(missing_ok=True)
