"""Few-shot prompt builder restricted to the private disjoint calibration pool."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from ..schemas import ReviewResult


REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
PROMPTS_ROOT = REPOSITORY_ROOT / "prompts"
SYSTEM = (PROMPTS_ROOT / "system_prompt.txt").read_text(encoding="utf-8")
MANIFEST_PATH = PROMPTS_ROOT / "calibration_pool" / "manifest.json"


def _jsonl_records(path: Path) -> list[dict[str, object]]:
    if not path.exists():
        raise FileNotFoundError(
            f"private calibration artifact is missing: {path}; "
            "build and annotate the disjoint calibration pool first"
        )
    records: list[dict[str, object]] = []
    with path.open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, start=1):
            try:
                value = json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(f"{path}:{line_number}: invalid JSON") from error
            if not isinstance(value, dict):
                raise ValueError(f"{path}:{line_number}: expected a JSON object")
            records.append(value)
    return records


def _dataset_hashes(path: Path) -> set[str]:
    hashes: set[str] = set()
    for line_number, record in enumerate(_jsonl_records(path), start=1):
        digest = record.get("code_sha256")
        code = record.get("code")
        if not isinstance(digest, str) or not isinstance(code, str):
            raise ValueError(f"{path}:{line_number}: missing code or code_sha256")
        actual_digest = hashlib.sha256(code.encode("utf-8")).hexdigest()
        if digest != actual_digest:
            raise ValueError(f"{path}:{line_number}: code_sha256 does not match code")
        hashes.add(digest)
    return hashes


def _load_examples() -> str:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    expected_manifest = {
        "pool_id": "private-drive-calibration-15-v1",
        "source": "unused_private_drive_submissions",
        "size": 15,
        "excluded_from_scoring": True,
        "benchmark_path": "data/dataset/raw/samples.jsonl",
        "calibration_path": "data/dataset/calibration/samples.jsonl",
        "exemplars_path": "data/dataset/calibration/few_shot_examples.jsonl",
    }
    if manifest != expected_manifest:
        raise ValueError("few-shot calibration pool manifest is not frozen")

    benchmark_path = REPOSITORY_ROOT / str(manifest["benchmark_path"])
    calibration_path = REPOSITORY_ROOT / str(manifest["calibration_path"])
    exemplars_path = REPOSITORY_ROOT / str(manifest["exemplars_path"])
    benchmark_hashes = _dataset_hashes(benchmark_path)
    calibration_hashes = _dataset_hashes(calibration_path)
    if len(calibration_hashes) != 15:
        raise ValueError("the frozen calibration pool must contain 15 unique programs")
    if benchmark_hashes & calibration_hashes:
        raise ValueError("calibration and scored benchmark code hashes overlap")

    blocks: list[str] = []
    seen_exemplars: set[str] = set()
    for line_number, record in enumerate(_jsonl_records(exemplars_path), start=1):
        code = record.get("code")
        digest = record.get("code_sha256")
        review = record.get("review")
        if not isinstance(code, str) or not isinstance(digest, str):
            raise ValueError(
                f"{exemplars_path}:{line_number}: exemplar requires code and code_sha256"
            )
        actual_digest = hashlib.sha256(code.encode("utf-8")).hexdigest()
        if digest != actual_digest:
            raise ValueError(
                f"{exemplars_path}:{line_number}: exemplar code hash mismatch"
            )
        if digest not in calibration_hashes or digest in benchmark_hashes:
            raise ValueError(
                f"{exemplars_path}:{line_number}: exemplar is not calibration-only"
            )
        if digest in seen_exemplars:
            raise ValueError(
                f"{exemplars_path}:{line_number}: duplicate few-shot exemplar"
            )
        validated_review = ReviewResult.model_validate(review)
        blocks.append(
            "### Example\n"
            f"Input:\n```python\n{code}\n```\n"
            f"Output:\n{validated_review.model_dump_json(indent=2)}\n"
        )
        seen_exemplars.add(digest)
    if not blocks:
        raise ValueError("at least one frozen calibration exemplar is required")
    return "\n".join(blocks)


def build_few_shot(preprocessed_code: str) -> tuple[str, str]:
    examples = _load_examples()
    user = (
        "Here are frozen examples selected only from the private, disjoint "
        "calibration pool:\n\n"
        f"{examples}\n\n"
        "### Now review this program\n"
        "No assignment specification is supplied, so report only "
        "specification-independent defects. Return ONLY the JSON object.\n\n"
        f"{preprocessed_code}"
    )
    return SYSTEM, user
