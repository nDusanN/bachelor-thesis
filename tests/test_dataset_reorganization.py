from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/dataset/reorganize_private_dataset.py"


def _write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def _sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def test_private_dataset_migration_preserves_canonical_and_archived_bytes(
    tmp_path: Path,
):
    root = tmp_path / "dataset"
    benchmark = b'{"sample_id":"benchmark"}\n'
    proposals = b'{"sample_id":"proposal"}\n'
    proposal_summary = b'{"records":200}\n'
    batch = b'{"batch":1}\n'
    audit = b'{"human_audit_status":"not_performed"}\n'
    calibration_work = b'{"temporary":true}\n'

    _write(root / "raw/samples.jsonl", benchmark)
    _write(root / "annotations/teacher-proposals-v1.jsonl", proposals)
    _write(
        root / "annotations/teacher-proposals-v1-summary.json",
        proposal_summary,
    )
    _write(root / "annotations/batches/teacher-batch-01.jsonl", batch)
    _write(root / "human_audit/audit-status-v1.1.json", audit)
    _write(root / "calibration/pilot-notes.json", calibration_work)

    subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--dataset-root",
            str(root),
            "--archive-label",
            "legacy-test",
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    expected = {
        root / "raw/samples.jsonl": benchmark,
        root
        / "annotation-stages/benchmark/teacher-proposals-v1.jsonl": proposals,
        root
        / "summaries/benchmark/teacher-proposals-v1-summary.json": (
            proposal_summary
        ),
        root
        / "internal/archive/legacy-test/annotations/batches"
        / "teacher-batch-01.jsonl": batch,
        root
        / "internal/archive/legacy-test/human_audit"
        / "audit-status-v1.1.json": audit,
        root
        / "internal/archive/legacy-test/calibration"
        / "pilot-notes.json": calibration_work,
    }
    for path, original in expected.items():
        assert path.read_bytes() == original
        assert hashlib.sha256(path.read_bytes()).hexdigest() == _sha256(
            original
        )


def test_private_dataset_migration_dry_run_changes_nothing(tmp_path: Path):
    root = tmp_path / "dataset"
    source = root / "adjudicated/reference-v1.jsonl"
    original = b'{"sample_id":"reference"}\n'
    _write(source, original)

    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--dataset-root",
            str(root),
            "--dry-run",
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    assert "WOULD MOVE" in result.stdout
    assert source.read_bytes() == original
    assert not (
        root / "reference/benchmark/reference-v1.jsonl"
    ).exists()


def test_private_dataset_migration_rejects_escaping_archive_label(
    tmp_path: Path,
):
    root = tmp_path / "dataset"
    source = root / "annotations/batches/private.jsonl"
    original = b'{"private":true}\n'
    _write(source, original)

    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--dataset-root",
            str(root),
            "--archive-label",
            "../../public",
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode != 0
    assert "one nonempty directory name" in result.stderr
    assert source.read_bytes() == original
    assert not (tmp_path / "public").exists()
