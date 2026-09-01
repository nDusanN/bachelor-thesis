from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from src.reviewer.result_bundle import (
    FrozenBundleSnapshot,
    verify_fetched_bundle,
    verify_hash_manifest,
)
from src.reviewer.preflight import sha256_file


CANONICAL = (
    Path(__file__).resolve().parents[1]
    / "experiments/results/runpod-return/final-20260831-r2"
)
CANONICAL_SHA256SUMS = (
    "e58e583be80ef355e45848144e510868a68d83de216da3e48361bc9c7928e114"
)


def test_hash_manifest_verifies_exact_file_set_and_content(tmp_path: Path):
    root = tmp_path / "runs"
    root.mkdir()
    artifact = root / "record.json"
    artifact.write_text('{"status":"complete"}\n', encoding="utf-8")
    (root / "SHA256SUMS").write_text(
        f"{sha256_file(artifact)}  record.json\n",
        encoding="utf-8",
    )

    report = verify_hash_manifest(root)
    assert report["hashed_file_count"] == 1

    artifact.write_text('{"status":"changed"}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="hash mismatch"):
        verify_hash_manifest(root)

    artifact.write_text('{"status":"complete"}\n', encoding="utf-8")
    (root / "extra.json").write_text("{}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="file set differs"):
        verify_hash_manifest(root)


def test_frozen_bundle_snapshot_reads_only_tracked_paths(tmp_path: Path):
    source = tmp_path / "source"
    source.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=source, check=True)
    (source / ".gitignore").write_text("private.json\n", encoding="utf-8")
    (source / "public.json").write_text('{"frozen":true}\n', encoding="utf-8")
    (source / "private.json").write_text('{"secret":true}\n', encoding="utf-8")
    subprocess.run(["git", "add", ".gitignore", "public.json"], cwd=source, check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.invalid",
            "commit",
            "-qm",
            "fixture",
        ],
        cwd=source,
        check=True,
    )
    bundle = tmp_path / "frozen.bundle"
    subprocess.run(
        ["git", "bundle", "create", str(bundle), "HEAD"],
        cwd=source,
        check=True,
    )

    with FrozenBundleSnapshot(bundle) as snapshot:
        assert snapshot.read_bytes("public.json") == b'{"frozen":true}\n'
        assert snapshot.contains_path("public.json")
        assert not snapshot.contains_path("private.json")


def test_old_gpu_run_id_is_never_accepted(tmp_path: Path):
    with pytest.raises(ValueError, match="old-GPU"):
        verify_fetched_bundle(
            tmp_path,
            expected_run_id="final-20260831",
        )


@pytest.mark.skipif(not CANONICAL.is_dir(), reason="private canonical bundle absent")
def test_imported_canonical_bundle_passes_strict_verification():
    report = verify_fetched_bundle(
        CANONICAL,
        expected_run_id="final-20260831-r2",
        expected_sha256sums_sha256=CANONICAL_SHA256SUMS,
    )
    assert report["all_present_acquisitions_complete"]
    assert report["runs"]["primary_matrix"]["failed_measured_records"] == 103
    assert report["runs"]["primary_matrix"]["completed_measured_records"] == 978
    assert report["runs"]["stability_subset"]["failed_measured_records"] == 6
    assert report["runs"]["ablation_context_reduction"]["failed_measured_records"] == 4
    assert report["seal"]["sealed_status"] == "failed"
    assert report["frozen_source"]["private_artifact_bytes_exposed"] is False
