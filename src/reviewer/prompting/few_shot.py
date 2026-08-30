"""Compact few-shot prompt restricted to verified calibration-only snippets."""

from __future__ import annotations

import ast
import hashlib
import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from ..preprocessing.raw import format_numbered_lines
from ..schemas.exemplar import (
    FEW_SHOT_EXEMPLAR_SCHEMA_VERSION,
    CompactFewShotExemplar,
    ExemplarRole,
    ExemplarSelectionKind,
)


REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
PROMPTS_ROOT = REPOSITORY_ROOT / "prompts"
SYSTEM = (PROMPTS_ROOT / "system_prompt.txt").read_text(encoding="utf-8")
MANIFEST_PATH = PROMPTS_ROOT / "calibration_pool" / "manifest.json"
FEW_SHOT_EXEMPLAR_COUNT = 3
FEW_SHOT_RENDERED_CHAR_LIMIT = 7500
REQUIRED_ROLES = {
    ExemplarRole.CLEAN,
    ExemplarRole.CORRECTNESS,
    ExemplarRole.RUNTIME,
}


@dataclass(frozen=True)
class FewShotBundle:
    rendered: str
    rendered_sha256: str
    rendered_char_count: int
    rendered_byte_count: int
    rendered_whitespace_token_count: int
    exemplar_ids: tuple[str, ...]
    parent_sample_ids: tuple[str, ...]


def _jsonl_records(path: Path) -> list[dict[str, object]]:
    if not path.exists():
        raise FileNotFoundError(
            f"private calibration artifact is missing: {path}; "
            "finalize compact calibration exemplars first"
        )
    records: list[dict[str, object]] = []
    with path.open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, start=1):
            if not line.strip():
                raise ValueError(f"{path}:{line_number}: blank JSONL record")
            try:
                value = json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(f"{path}:{line_number}: invalid JSON") from error
            if not isinstance(value, dict):
                raise ValueError(f"{path}:{line_number}: expected a JSON object")
            records.append(value)
    return records


def _dataset_records(
    path: Path,
) -> tuple[dict[str, tuple[str, str]], set[str]]:
    by_id: dict[str, tuple[str, str]] = {}
    hashes: set[str] = set()
    for line_number, record in enumerate(_jsonl_records(path), start=1):
        sample_id = record.get("sample_id")
        digest = record.get("code_sha256")
        code = record.get("code")
        if (
            not isinstance(sample_id, str)
            or not isinstance(digest, str)
            or not isinstance(code, str)
        ):
            raise ValueError(
                f"{path}:{line_number}: missing sample_id, code, or code_sha256"
            )
        if sample_id in by_id:
            raise ValueError(f"{path}:{line_number}: duplicate sample_id")
        actual_digest = hashlib.sha256(code.encode("utf-8")).hexdigest()
        if digest != actual_digest:
            raise ValueError(f"{path}:{line_number}: code_sha256 does not match code")
        if digest in hashes:
            raise ValueError(f"{path}:{line_number}: duplicate code_sha256")
        by_id[sample_id] = (code, digest)
        hashes.add(digest)
    return by_id, hashes


def _symbol_ranges(code: str) -> dict[str, list[tuple[int, int]]]:
    tree = ast.parse(code)
    ranges: dict[str, list[tuple[int, int]]] = {}

    def collect(nodes: list[ast.stmt], prefix: str = "") -> None:
        for node in nodes:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                qualified = f"{prefix}.{node.name}" if prefix else node.name
                decorators = getattr(node, "decorator_list", [])
                start = min(
                    [node.lineno, *(decorator.lineno for decorator in decorators)]
                )
                end = node.end_lineno or node.lineno
                ranges.setdefault(qualified, []).append((start, end))
                collect(node.body, qualified)

    collect(tree.body)
    return ranges


def _expected_snippet(
    exemplar: CompactFewShotExemplar,
    parent_code: str,
) -> str:
    source_lines = parent_code.splitlines(keepends=True)
    selection = exemplar.selection
    if selection.line_end > len(source_lines):
        raise ValueError(
            f"{exemplar.exemplar_id}: selection exceeds parent source length"
        )
    if selection.line_start == 1 and selection.line_end == len(source_lines):
        raise ValueError(
            f"{exemplar.exemplar_id}: full calibration programs are forbidden"
        )
    if selection.kind == ExemplarSelectionKind.AST_SYMBOL:
        assert selection.symbol is not None
        candidates = _symbol_ranges(parent_code).get(selection.symbol, [])
        if len(candidates) != 1:
            raise ValueError(
                f"{exemplar.exemplar_id}: AST symbol must resolve exactly once"
            )
        if candidates[0] != (selection.line_start, selection.line_end):
            raise ValueError(
                f"{exemplar.exemplar_id}: AST symbol range does not match selection"
            )
    return "".join(
        source_lines[selection.line_start - 1 : selection.line_end]
    )


def _render_exemplar(exemplar: CompactFewShotExemplar) -> str:
    selection = exemplar.selection
    numbered = format_numbered_lines(
        enumerate(
            exemplar.snippet.splitlines(),
            start=selection.line_start,
        )
    )
    return (
        f"### Compact calibration exemplar: {exemplar.role.value}\n"
        f"Input (original parent lines {selection.line_start}-"
        f"{selection.line_end}):\n{numbered}\n"
        f"Output:\n{exemplar.prediction.model_dump_json(indent=2)}\n"
    )


@lru_cache(maxsize=1)
def _load_bundle() -> FewShotBundle:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    expected_manifest = {
        "pool_id": "private-drive-calibration-15-v1",
        "source": "unused_private_drive_submissions",
        "size": 15,
        "excluded_from_scoring": True,
        "benchmark_path": "data/dataset/raw/samples.jsonl",
        "calibration_path": "data/dataset/calibration/samples.jsonl",
        "exemplars_path": "data/dataset/calibration/few_shot_examples.jsonl",
        "exemplar_schema_version": "few-shot-exemplar-v1.0.0",
        "exemplar_count": 3,
        "exemplar_roles": ["clean", "correctness", "runtime"],
        "selected_before_benchmark_inference": True,
        "whole_program_exemplars_forbidden": True,
        "max_snippet_chars": 1500,
        "max_source_lines": 50,
        "max_rendered_chars": 7500,
    }
    if manifest != expected_manifest:
        raise ValueError("few-shot calibration pool manifest is not frozen")

    benchmark_path = REPOSITORY_ROOT / str(manifest["benchmark_path"])
    calibration_path = REPOSITORY_ROOT / str(manifest["calibration_path"])
    exemplars_path = REPOSITORY_ROOT / str(manifest["exemplars_path"])
    benchmark_by_id, benchmark_hashes = _dataset_records(benchmark_path)
    calibration_by_id, calibration_hashes = _dataset_records(calibration_path)
    if len(calibration_hashes) != 15:
        raise ValueError("the frozen calibration pool must contain 15 programs")
    if benchmark_hashes & calibration_hashes:
        raise ValueError("calibration and benchmark code hashes overlap")
    if set(benchmark_by_id) & set(calibration_by_id):
        raise ValueError("calibration and benchmark sample IDs overlap")

    raw_exemplars = _jsonl_records(exemplars_path)
    if len(raw_exemplars) != FEW_SHOT_EXEMPLAR_COUNT:
        raise ValueError("few-shot prompt requires exactly three compact exemplars")
    exemplars = [
        CompactFewShotExemplar.model_validate(record) for record in raw_exemplars
    ]
    if {exemplar.role for exemplar in exemplars} != REQUIRED_ROLES:
        raise ValueError(
            "few-shot exemplars require clean, correctness, and runtime balance"
        )
    if len({exemplar.exemplar_id for exemplar in exemplars}) != len(exemplars):
        raise ValueError("few-shot exemplar IDs must be unique")
    if len({exemplar.parent_sample_id for exemplar in exemplars}) != len(exemplars):
        raise ValueError("few-shot exemplars must use three distinct parents")

    blocks: list[str] = []
    for exemplar in sorted(exemplars, key=lambda item: item.role.value):
        parent = calibration_by_id.get(exemplar.parent_sample_id)
        if parent is None:
            raise ValueError(
                f"{exemplar.exemplar_id}: parent is not in calibration pool"
            )
        parent_code, parent_digest = parent
        if exemplar.parent_code_sha256 != parent_digest:
            raise ValueError(
                f"{exemplar.exemplar_id}: parent code hash does not match"
            )
        expected_snippet = _expected_snippet(exemplar, parent_code)
        if exemplar.snippet != expected_snippet:
            raise ValueError(
                f"{exemplar.exemplar_id}: snippet is not exact parent source"
            )
        actual_snippet_hash = hashlib.sha256(
            exemplar.snippet.encode("utf-8")
        ).hexdigest()
        if exemplar.snippet_sha256 != actual_snippet_hash:
            raise ValueError(
                f"{exemplar.exemplar_id}: snippet_sha256 does not match"
            )
        blocks.append(_render_exemplar(exemplar))

    rendered = "\n".join(blocks)
    if len(rendered) > FEW_SHOT_RENDERED_CHAR_LIMIT:
        raise ValueError(
            f"rendered exemplars exceed {FEW_SHOT_RENDERED_CHAR_LIMIT} characters"
        )
    return FewShotBundle(
        rendered=rendered,
        rendered_sha256=hashlib.sha256(rendered.encode("utf-8")).hexdigest(),
        rendered_char_count=len(rendered),
        rendered_byte_count=len(rendered.encode("utf-8")),
        rendered_whitespace_token_count=len(rendered.split()),
        exemplar_ids=tuple(
            exemplar.exemplar_id
            for exemplar in sorted(exemplars, key=lambda item: item.role.value)
        ),
        parent_sample_ids=tuple(
            exemplar.parent_sample_id
            for exemplar in sorted(exemplars, key=lambda item: item.role.value)
        ),
    )


def few_shot_artifact_hashes() -> dict[str, str]:
    """Validate and fingerprint every artifact used by compact exemplars."""

    bundle = _load_bundle()
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    paths = {
        "calibration_manifest": MANIFEST_PATH,
        "scored_benchmark": REPOSITORY_ROOT / str(manifest["benchmark_path"]),
        "calibration_pool": REPOSITORY_ROOT / str(manifest["calibration_path"]),
        "few_shot_examples": REPOSITORY_ROOT / str(manifest["exemplars_path"]),
    }
    hashes = {
        name: hashlib.sha256(path.read_bytes()).hexdigest()
        for name, path in paths.items()
    }
    hashes["rendered_few_shot_examples"] = bundle.rendered_sha256
    return hashes


def few_shot_artifact_summary() -> dict[str, object]:
    bundle = _load_bundle()
    return {
        "schema_version": FEW_SHOT_EXEMPLAR_SCHEMA_VERSION,
        "exemplar_count": FEW_SHOT_EXEMPLAR_COUNT,
        "required_roles": sorted(role.value for role in REQUIRED_ROLES),
        "rendered_sha256": bundle.rendered_sha256,
        "rendered_char_count": bundle.rendered_char_count,
        "rendered_byte_count": bundle.rendered_byte_count,
        "rendered_whitespace_token_count": (
            bundle.rendered_whitespace_token_count
        ),
        "rendered_char_limit": FEW_SHOT_RENDERED_CHAR_LIMIT,
        "exemplar_ids": list(bundle.exemplar_ids),
        "parent_sample_ids": list(bundle.parent_sample_ids),
    }


def build_few_shot(preprocessed_code: str) -> tuple[str, str]:
    examples = _load_bundle().rendered
    user = (
        "Here are exactly three frozen compact snippets selected only from the "
        "private, disjoint calibration pool:\n\n"
        f"{examples}\n\n"
        "### Now review this program\n"
        "No assignment specification is supplied, so report only "
        "specification-independent defects. Return ONLY the JSON object.\n\n"
        f"{preprocessed_code}"
    )
    return SYSTEM, user
