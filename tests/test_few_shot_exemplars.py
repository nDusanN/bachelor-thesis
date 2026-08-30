from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src.reviewer.prompting import few_shot


@pytest.fixture(autouse=True)
def _clear_few_shot_cache():
    few_shot._load_bundle.cache_clear()
    yield
    few_shot._load_bundle.cache_clear()


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _raw_record(sample_id: str, code: str) -> dict[str, object]:
    return {
        "sample_id": sample_id,
        "code": code,
        "code_sha256": _digest(code),
    }


def _prediction(
    issue_type: str | None,
    line: int,
) -> dict[str, object]:
    issues = []
    if issue_type is not None:
        issues.append(
            {
                "issue_type": issue_type,
                "severity": "high",
                "line_start": line,
                "line_end": line,
                "description": "The selected code has an objective defect.",
                "evidence": "The selected operation produces a reproducible bad behavior.",
                "trigger": "A concrete valid input reaches this selected statement.",
                "suggestion": "Replace the selected operation with the correct behavior.",
            }
        )
    return {
        "schema_version": "review-prediction-v1.0.0",
        "issues": issues,
        "quality_findings": [],
    }


def _exemplar(
    exemplar_id: str,
    role: str,
    parent: dict[str, object],
    *,
    line_start: int,
    line_end: int,
    symbol: str | None,
    issue_line: int,
) -> dict[str, object]:
    code = str(parent["code"])
    snippet = "".join(code.splitlines(keepends=True)[line_start - 1 : line_end])
    return {
        "schema_version": "few-shot-exemplar-v1.0.0",
        "exemplar_id": exemplar_id,
        "role": role,
        "parent_sample_id": parent["sample_id"],
        "parent_code_sha256": parent["code_sha256"],
        "selection": {
            "kind": "ast_symbol" if symbol is not None else "line_range",
            "line_start": line_start,
            "line_end": line_end,
            "symbol": symbol,
        },
        "snippet": snippet,
        "snippet_sha256": _digest(snippet),
        "verification": {
            "status": "independently_verified",
            "verifier": "author",
            "method": "manual_trace",
            "rationale": "The isolated snippet was checked independently of benchmark results.",
            "verified_at": "2026-08-30T15:00:00+02:00",
        },
        "prediction": _prediction(None if role == "clean" else role, issue_line),
    }


def _write_jsonl(path: Path, records: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "".join(json.dumps(record) + "\n" for record in records),
        encoding="utf-8",
    )


def _fixture(tmp_path: Path, monkeypatch) -> tuple[Path, list[dict[str, object]]]:
    benchmark = [_raw_record("benchmark-001", "value = 999\n")]
    selected = [
        _raw_record(
            "calibration-clean",
            "def add(a, b):\n    return a + b\n\nprint(add(1, 2))\n",
        ),
        _raw_record(
            "calibration-correctness",
            "def absolute(value):\n    if value < 0:\n        return value\n    return value\n\nprint(absolute(-1))\n",
        ),
        _raw_record(
            "calibration-runtime",
            "def first(items):\n    return items[0]\n\nprint(first([1]))\n",
        ),
    ]
    calibration = [
        *selected,
        *[
            _raw_record(
                f"calibration-{index:03d}",
                f"value_{index} = {index}\nprint(value_{index})\n",
            )
            for index in range(12)
        ],
    ]
    exemplars = [
        _exemplar(
            "EX-CLEAN",
            "clean",
            selected[0],
            line_start=1,
            line_end=2,
            symbol=None,
            issue_line=2,
        ),
        _exemplar(
            "EX-CORRECTNESS",
            "correctness",
            selected[1],
            line_start=1,
            line_end=4,
            symbol="absolute",
            issue_line=3,
        ),
        _exemplar(
            "EX-RUNTIME",
            "runtime",
            selected[2],
            line_start=1,
            line_end=2,
            symbol="first",
            issue_line=2,
        ),
    ]

    _write_jsonl(tmp_path / "data/dataset/raw/samples.jsonl", benchmark)
    _write_jsonl(
        tmp_path / "data/dataset/calibration/samples.jsonl",
        calibration,
    )
    exemplar_path = (
        tmp_path / "data/dataset/calibration/few_shot_examples.jsonl"
    )
    _write_jsonl(exemplar_path, exemplars)
    manifest_path = tmp_path / "prompts/calibration_pool/manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(
            {
                "pool_id": "private-drive-calibration-15-v1",
                "source": "unused_private_drive_submissions",
                "size": 15,
                "excluded_from_scoring": True,
                "benchmark_path": "data/dataset/raw/samples.jsonl",
                "calibration_path": "data/dataset/calibration/samples.jsonl",
                "exemplars_path": (
                    "data/dataset/calibration/few_shot_examples.jsonl"
                ),
                "exemplar_schema_version": "few-shot-exemplar-v1.0.0",
                "exemplar_count": 3,
                "exemplar_roles": ["clean", "correctness", "runtime"],
                "selected_before_benchmark_inference": True,
                "whole_program_exemplars_forbidden": True,
                "max_snippet_chars": 1500,
                "max_source_lines": 50,
                "max_rendered_chars": 7500,
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(few_shot, "REPOSITORY_ROOT", tmp_path)
    monkeypatch.setattr(few_shot, "MANIFEST_PATH", manifest_path)
    few_shot._load_bundle.cache_clear()
    return exemplar_path, exemplars


def test_compact_exemplars_are_balanced_bounded_and_provenance_verified(
    tmp_path: Path,
    monkeypatch,
):
    _fixture(tmp_path, monkeypatch)
    summary = few_shot.few_shot_artifact_summary()
    assert summary["exemplar_count"] == 3
    assert summary["required_roles"] == ["clean", "correctness", "runtime"]
    assert summary["rendered_char_count"] <= summary["rendered_char_limit"]
    assert summary["rendered_whitespace_token_count"] > 0
    assert len(summary["rendered_sha256"]) == 64


def test_compact_exemplars_reject_snippet_or_parent_mismatch(
    tmp_path: Path,
    monkeypatch,
):
    path, exemplars = _fixture(tmp_path, monkeypatch)
    exemplars[0]["snippet"] = "return 123\n"
    exemplars[0]["snippet_sha256"] = _digest("return 123\n")
    _write_jsonl(path, exemplars)
    few_shot._load_bundle.cache_clear()
    with pytest.raises(ValueError, match="exact parent source"):
        few_shot.few_shot_artifact_summary()


def test_compact_exemplars_reject_overlap_and_missing_role_balance(
    tmp_path: Path,
    monkeypatch,
):
    path, exemplars = _fixture(tmp_path, monkeypatch)
    calibration_first = json.loads(
        (tmp_path / "data/dataset/calibration/samples.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()[0]
    )
    overlap = {**calibration_first, "sample_id": "benchmark-overlap"}
    _write_jsonl(tmp_path / "data/dataset/raw/samples.jsonl", [overlap])
    few_shot._load_bundle.cache_clear()
    with pytest.raises(ValueError, match="overlap"):
        few_shot.few_shot_artifact_summary()

    _write_jsonl(
        tmp_path / "data/dataset/raw/samples.jsonl",
        [_raw_record("benchmark-001", "value = 999\n")],
    )
    exemplars[2]["role"] = "clean"
    exemplars[2]["prediction"] = _prediction(None, 2)
    _write_jsonl(path, exemplars)
    few_shot._load_bundle.cache_clear()
    with pytest.raises(ValueError, match="clean, correctness, and runtime"):
        few_shot.few_shot_artifact_summary()


def test_compact_exemplars_reject_incomplete_label_and_size_overflow(
    tmp_path: Path,
    monkeypatch,
):
    path, exemplars = _fixture(tmp_path, monkeypatch)
    exemplars[0]["prediction"] = _prediction("correctness", 2)
    _write_jsonl(path, exemplars)
    few_shot._load_bundle.cache_clear()
    with pytest.raises(ValueError, match="clean exemplar"):
        few_shot.few_shot_artifact_summary()

    _write_jsonl(path, _fixture(tmp_path, monkeypatch)[1])
    monkeypatch.setattr(few_shot, "FEW_SHOT_RENDERED_CHAR_LIMIT", 10)
    few_shot._load_bundle.cache_clear()
    with pytest.raises(ValueError, match="rendered exemplars exceed"):
        few_shot.few_shot_artifact_summary()
