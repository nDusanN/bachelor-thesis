"""Load committed demo samples or the private JSONL benchmark."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from .schemas.reference import EvaluationScope, ReferenceAnnotation


@dataclass(frozen=True)
class Sample:
    sample_id: str
    source: Path
    code: str
    reference: ReferenceAnnotation

    @property
    def ground_truth(self) -> ReferenceAnnotation:
        """Compatibility name for callers written before the schema migration."""

        return self.reference


def _read_jsonl(path: Path) -> list[dict[str, object]]:
    records: list[dict[str, object]] = []
    with path.open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, start=1):
            if not line.strip():
                raise ValueError(f"{path}:{line_number}: blank JSONL records are forbidden")
            try:
                record = json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(f"{path}:{line_number}: invalid JSON: {error}") from error
            if not isinstance(record, dict):
                raise ValueError(f"{path}:{line_number}: record must be a JSON object")
            records.append(record)
    return records


def _index_references(path: Path) -> dict[str, ReferenceAnnotation]:
    if path.is_dir():
        raw_references = [
            json.loads(reference_path.read_text(encoding="utf-8"))
            for reference_path in sorted(path.glob("*.json"))
        ]
    else:
        raw_references = _read_jsonl(path)

    references: dict[str, ReferenceAnnotation] = {}
    for raw_reference in raw_references:
        reference = ReferenceAnnotation.model_validate(raw_reference)
        if reference.sample_id in references:
            raise ValueError(f"duplicate reference sample_id: {reference.sample_id}")
        references[reference.sample_id] = reference
    return references


def _directory_samples(path: Path) -> Iterable[tuple[str, str, Path]]:
    for source_path in sorted(path.glob("*.py")):
        yield source_path.stem, source_path.read_text(encoding="utf-8"), source_path


def _jsonl_samples(path: Path) -> Iterable[tuple[str, str, Path]]:
    seen: set[str] = set()
    for line_number, record in enumerate(_read_jsonl(path), start=1):
        sample_id = record.get("sample_id")
        code = record.get("code")
        if not isinstance(sample_id, str) or not isinstance(code, str):
            raise ValueError(
                f"{path}:{line_number}: raw record requires string sample_id and code"
            )
        if sample_id in seen:
            raise ValueError(f"{path}:{line_number}: duplicate sample_id {sample_id!r}")
        annotation = record.get("annotation")
        if annotation != {"status": "unlabeled", "ground_truth": None}:
            raise ValueError(
                f"{path}:{line_number}: raw benchmark must not embed annotations"
            )
        declared_digest = record.get("code_sha256")
        actual_digest = hashlib.sha256(code.encode("utf-8")).hexdigest()
        if declared_digest != actual_digest:
            raise ValueError(
                f"{path}:{line_number}: code_sha256 does not match source code"
            )
        seen.add(sample_id)
        yield sample_id, code, path


def load_samples(
    samples_path: str | Path,
    references_path: str | Path,
    *,
    scopes: Iterable[EvaluationScope | str] = (EvaluationScope.CORE,),
) -> list[Sample]:
    source_path = Path(samples_path)
    reference_path = Path(references_path)
    if not source_path.exists():
        raise FileNotFoundError(f"sample source does not exist: {source_path}")
    if not reference_path.exists():
        raise FileNotFoundError(f"reference source does not exist: {reference_path}")

    references = _index_references(reference_path)
    included_scopes = {EvaluationScope(scope) for scope in scopes}
    source_records = (
        _directory_samples(source_path)
        if source_path.is_dir()
        else _jsonl_samples(source_path)
    )

    samples: list[Sample] = []
    seen_samples: set[str] = set()
    for sample_id, code, source in source_records:
        seen_samples.add(sample_id)
        reference = references.get(sample_id)
        if reference is None:
            continue
        digest = hashlib.sha256(code.encode("utf-8")).hexdigest()
        if digest != reference.code_sha256:
            raise ValueError(
                f"code hash mismatch for {sample_id}: reference is not for this source"
            )
        if reference.eligibility.scope not in included_scopes:
            continue
        samples.append(
            Sample(
                sample_id=sample_id,
                source=source,
                code=code,
                reference=reference,
            )
        )

    unknown_references = set(references) - seen_samples
    if unknown_references:
        unknown = ", ".join(sorted(unknown_references)[:5])
        raise ValueError(f"reference records have no matching source sample: {unknown}")
    return samples
