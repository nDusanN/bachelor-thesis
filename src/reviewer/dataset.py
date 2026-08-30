"""Load committed demo samples or the private JSONL benchmark."""

from __future__ import annotations

import ast
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Protocol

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

    @property
    def code_sha256(self) -> str:
        return hashlib.sha256(self.code.encode("utf-8")).hexdigest()

    @property
    def reference_sha256(self) -> str:
        canonical = json.dumps(
            self.reference.model_dump(mode="json"),
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    @property
    def scope(self) -> str:
        return self.reference.eligibility.scope.value

    @property
    def length_band(self) -> str:
        return self.reference.eligibility.length_band.value


@dataclass(frozen=True)
class DiagnosticSample:
    """Unlabeled calibration input used only for non-scored hardware timing."""

    sample_id: str
    source: Path
    code: str
    declared_code_sha256: str
    length_band: str

    @property
    def code_sha256(self) -> str:
        return self.declared_code_sha256

    @property
    def reference_sha256(self) -> None:
        return None

    @property
    def scope(self) -> str:
        return "calibration"


class ReviewSample(Protocol):
    sample_id: str
    source: Path
    code: str
    length_band: str
    scope: str

    @property
    def code_sha256(self) -> str: ...

    @property
    def reference_sha256(self) -> str | None: ...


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
        code = source_path.read_text(encoding="utf-8")
        try:
            ast.parse(code)
        except SyntaxError as error:
            raise ValueError(f"{source_path}: source is not syntax-valid") from error
        yield source_path.stem, code, source_path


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
        try:
            ast.parse(code)
        except SyntaxError as error:
            raise ValueError(
                f"{path}:{line_number}: source is not syntax-valid"
            ) from error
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
    seen_hashes: dict[str, str] = {}
    missing_references: list[str] = []
    for sample_id, code, source in source_records:
        seen_samples.add(sample_id)
        reference = references.get(sample_id)
        if reference is None:
            missing_references.append(sample_id)
            continue
        digest = hashlib.sha256(code.encode("utf-8")).hexdigest()
        duplicate_sample = seen_hashes.get(digest)
        if duplicate_sample is not None:
            raise ValueError(
                f"duplicate source code hash for {duplicate_sample} and {sample_id}"
            )
        seen_hashes[digest] = sample_id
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

    if missing_references:
        missing = ", ".join(sorted(missing_references)[:5])
        raise ValueError(f"source samples have no matching frozen reference: {missing}")
    unknown_references = set(references) - seen_samples
    if unknown_references:
        unknown = ", ".join(sorted(unknown_references)[:5])
        raise ValueError(f"reference records have no matching source sample: {unknown}")
    return samples


def load_diagnostic_samples(samples_path: str | Path) -> list[DiagnosticSample]:
    path = Path(samples_path)
    if not path.is_file():
        raise FileNotFoundError(
            f"diagnostic samples must be a raw JSONL file: {path}"
        )
    samples: list[DiagnosticSample] = []
    seen_ids: set[str] = set()
    seen_hashes: set[str] = set()
    for line_number, record in enumerate(_read_jsonl(path), start=1):
        sample_id = record.get("sample_id")
        code = record.get("code")
        digest = record.get("code_sha256")
        metadata = record.get("metadata")
        annotation = record.get("annotation")
        if (
            not isinstance(sample_id, str)
            or not isinstance(code, str)
            or not isinstance(digest, str)
            or not isinstance(metadata, dict)
        ):
            raise ValueError(
                f"{path}:{line_number}: diagnostic record lacks required fields"
            )
        length_band = metadata.get("length_band")
        if length_band not in {"short", "medium", "long"}:
            raise ValueError(
                f"{path}:{line_number}: invalid or missing length_band"
            )
        actual_digest = hashlib.sha256(code.encode("utf-8")).hexdigest()
        if actual_digest != digest:
            raise ValueError(f"{path}:{line_number}: code_sha256 does not match code")
        if sample_id in seen_ids or digest in seen_hashes:
            raise ValueError(f"{path}:{line_number}: duplicate diagnostic sample")
        if annotation != {"status": "unlabeled", "ground_truth": None}:
            raise ValueError(
                f"{path}:{line_number}: diagnostic samples must remain unlabeled"
            )
        try:
            ast.parse(code)
        except SyntaxError as error:
            raise ValueError(
                f"{path}:{line_number}: source is not syntax-valid"
            ) from error
        seen_ids.add(sample_id)
        seen_hashes.add(digest)
        samples.append(
            DiagnosticSample(
                sample_id=sample_id,
                source=path,
                code=code,
                declared_code_sha256=digest,
                length_band=length_band,
            )
        )
    return samples
