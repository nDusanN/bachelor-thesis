from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from scripts.dataset.build_raw_dataset import (
    Candidate,
    select_stratified_calibration,
    validate_calibration_pool,
)
from scripts.dataset.validate_jsonl import validate_disjoint
from src.reviewer.dataset import load_samples


ROOT = Path(__file__).resolve().parents[1]


def raw_record(sample_id: str, code: str) -> dict[str, object]:
    return {
        "sample_id": sample_id,
        "dataset_version": "0.2.0",
        "language": "python",
        "code": code,
        "code_sha256": hashlib.sha256(code.encode()).hexdigest(),
        "provenance": {},
        "metadata": {"syntax_valid": True},
        "annotation": {"status": "unlabeled", "ground_truth": None},
    }


def write_jsonl(path: Path, records: list[dict[str, object]]) -> None:
    path.write_text(
        "".join(json.dumps(record) + "\n" for record in records),
        encoding="utf-8",
    )


def test_demo_loader_validates_reference_hashes_and_scopes():
    samples = load_samples(
        ROOT / "examples" / "python-samples",
        ROOT / "examples" / "reference-annotations",
    )
    assert [sample.sample_id for sample in samples] == [
        "binary_search_buggy",
        "factorial_buggy",
        "list_dedup_clean",
    ]


def test_loader_fails_when_any_source_lacks_a_frozen_reference(tmp_path: Path):
    samples = tmp_path / "samples"
    references = tmp_path / "references"
    samples.mkdir()
    references.mkdir()
    (samples / "orphan.py").write_text("print(1)\n", encoding="utf-8")
    with pytest.raises(ValueError, match="no matching frozen reference"):
        load_samples(samples, references)


def test_jsonl_validator_rejects_benchmark_calibration_hash_overlap(tmp_path: Path):
    benchmark = tmp_path / "benchmark.jsonl"
    calibration = tmp_path / "calibration.jsonl"
    shared = raw_record("benchmark-001", "print(1)\n")
    duplicate_code = {**shared, "sample_id": "calibration-001"}
    write_jsonl(benchmark, [shared])
    write_jsonl(calibration, [duplicate_code])
    with pytest.raises(ValueError, match="code hashes"):
        validate_disjoint(benchmark, calibration)


def test_build_validation_requires_15_disjoint_calibration_records():
    benchmark = [
        raw_record(f"benchmark-{index:03d}", f"value = {index}\n")
        for index in range(200)
    ]
    calibration = [
        raw_record(f"calibration-{index:03d}", f"print({index})\n")
        for index in range(15)
    ]
    validate_calibration_pool(benchmark, calibration)

    with pytest.raises(ValueError, match="exactly 15"):
        validate_calibration_pool(benchmark, calibration[:-1])

    overlapping = [*calibration[:-1], {**benchmark[0], "sample_id": "calibration-x"}]
    with pytest.raises(ValueError, match="overlap"):
        validate_calibration_pool(benchmark, overlapping)


def test_calibration_selection_spans_year_length_and_complexity():
    by_year: dict[str, list[Candidate]] = {}
    index = 1
    for year in ("2019/20", "2020/21", "2021/22"):
        by_year[year] = []
        for length in ("short", "medium", "long"):
            for complexity in ("low", "moderate", "high"):
                by_year[year].append(
                    Candidate(
                        academic_year=year,
                        code=f"value = {index}\n",
                        code_sha256=f"{index:064x}",
                        syntax_valid=True,
                        length_band=length,
                        complexity_band=complexity,
                    )
                )
                index += 1

    selected = select_stratified_calibration(by_year, 15)
    assert len(selected) == 15
    assert {candidate.academic_year for candidate in selected} == set(by_year)
    assert {candidate.length_band for candidate in selected} == {
        "short",
        "medium",
        "long",
    }
    assert {candidate.complexity_band for candidate in selected} == {
        "low",
        "moderate",
        "high",
    }


def test_private_calibration_paths_are_ignored():
    gitignore = (ROOT / ".gitignore").read_text()
    assert "data/dataset/raw/*.jsonl" in gitignore
    assert "data/dataset/calibration/*.jsonl" in gitignore
    assert "data/dataset/annotation-stages/**/*.jsonl" in gitignore
    assert "data/dataset/reference/**/*.jsonl" in gitignore
    assert "data/dataset/summaries/**/*.json" in gitignore
