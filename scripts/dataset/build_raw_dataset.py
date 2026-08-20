"""Build a valid, anonymized JSONL corpus from the legacy draft and Drive archives."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import warnings
import zipfile
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Iterable


DATASET_VERSION = "0.2.0"
LEGACY_RECORD_START = re.compile(
    r'(?m)^\{\n\s+"task_id":\s*"(?P<task_id>[^"]+)"'
)
LEGACY_CODE = re.compile(
    r'\n\s+"code":\s*"(.*?)",\n\s+"ground_truth"\s*:', re.DOTALL
)
YEAR = re.compile(r'"year":\s*(\d{4})')
DATASET = re.compile(r'"dataset":\s*"([^"]+)"')
COHORT = re.compile(r"^(?P<start>\d{2})(?P<end>\d{2})_ASP1_DZ1$")
IGNORED_PARTS = {
    "__MACOSX",
    ".git",
    ".venv",
    "venv",
    "site-packages",
    "__pycache__",
}


@dataclass(frozen=True)
class Candidate:
    academic_year: str
    code: str
    code_sha256: str
    syntax_valid: bool
    length_band: str
    complexity_band: str


def length_band(lines_of_code: int) -> str:
    if lines_of_code <= 100:
        return "short"
    if lines_of_code <= 400:
        return "medium"
    return "long"


def complexity_band(tree: ast.AST | None) -> str:
    if tree is None:
        return "unknown"
    decision_nodes = (
        ast.If,
        ast.For,
        ast.AsyncFor,
        ast.While,
        ast.Try,
        ast.BoolOp,
        ast.IfExp,
        ast.comprehension,
    )
    score = 1 + sum(isinstance(node, decision_nodes) for node in ast.walk(tree))
    if score <= 10:
        return "low"
    if score <= 25:
        return "moderate"
    return "high"


def normalize_code(code: str) -> str:
    return code.replace("\ufeff", "").replace("\r\n", "\n").replace("\r", "\n").rstrip() + "\n"


def code_metadata(code: str) -> dict[str, object]:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        try:
            tree = ast.parse(code)
            syntax_valid = True
        except SyntaxError:
            tree = None
            syntax_valid = False

    has_classes = bool(tree and any(isinstance(node, ast.ClassDef) for node in ast.walk(tree)))
    lines_of_code = len(code.splitlines())
    return {
        "lines_of_code": lines_of_code,
        "length_band": length_band(lines_of_code),
        "structural_complexity_band": complexity_band(tree),
        "has_io": bool(re.search(r"\b(input|print)\s*\(", code)),
        "has_menu_loop": bool(
            re.search(r"\bwhile\s*(?:\(\s*)?True(?:\s*\))?\s*:", code)
            and re.search(r"\binput\s*\(", code)
        ),
        "has_classes": has_classes,
        "syntax_valid": syntax_valid,
    }


def make_record(
    *,
    sample_id: str,
    code: str,
    academic_year: str,
    source_kind: str,
    split: str,
    legacy_task_id: str | None = None,
) -> dict[str, object]:
    code = normalize_code(code)
    digest = hashlib.sha256(code.encode("utf-8")).hexdigest()
    provenance: dict[str, object] = {
        "corpus": "ETF ASP1 student submissions",
        "academic_year": academic_year,
        "assignment": "DZ1",
        "source_kind": source_kind,
        "split": split,
        "access": "restricted_research_use",
    }
    if legacy_task_id:
        provenance["legacy_task_id"] = legacy_task_id

    return {
        "sample_id": sample_id,
        "dataset_version": DATASET_VERSION,
        "language": "python",
        "code": code,
        "code_sha256": digest,
        "provenance": provenance,
        "metadata": code_metadata(code),
        "annotation": {
            "status": "unlabeled",
            "ground_truth": None,
        },
    }


def recover_legacy_records(path: Path) -> list[dict[str, object]]:
    text = path.read_text(encoding="utf-8")
    starts = list(LEGACY_RECORD_START.finditer(text))
    recovered: list[tuple[str, int, str, str]] = []

    for index, start in enumerate(starts):
        end = starts[index + 1].start() if index + 1 < len(starts) else len(text)
        chunk = text[start.start() : end]
        code_match = LEGACY_CODE.search(chunk)
        year_match = YEAR.search(chunk)
        dataset_match = DATASET.search(chunk)
        if not code_match or not year_match or not dataset_match:
            continue
        code = code_match.group(1)
        if code == "...":
            continue
        recovered.append(
            (
                start.group("task_id"),
                int(year_match.group(1)),
                dataset_match.group(1),
                code,
            )
        )

    if len(recovered) != 68:
        raise ValueError(f"Expected 68 recoverable legacy records, found {len(recovered)}")

    year_counters: defaultdict[int, int] = defaultdict(int)
    records: list[dict[str, object]] = []
    for legacy_task_id, year, dataset_name, code in recovered:
        if dataset_name.lower() != "dz1":
            raise ValueError(f"Unexpected legacy dataset: {dataset_name}")
        year_counters[year] += 1
        sample_id = f"asp1-dz1-{year}-{year_counters[year]:03d}"
        records.append(
            make_record(
                sample_id=sample_id,
                code=code,
                academic_year=str(year),
                source_kind="legacy_recovery",
                split="benchmark",
                legacy_task_id=legacy_task_id,
            )
        )
    return records


def decode_source(raw: bytes) -> str | None:
    for encoding in ("utf-8", "cp1250", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return None


def academic_year(directory_name: str) -> str:
    match = COHORT.match(directory_name)
    if not match:
        raise ValueError(f"Unsupported cohort directory: {directory_name}")
    start = int(match.group("start"))
    end = int(match.group("end"))
    return f"20{start:02d}/{end:02d}"


def safe_python_members(archive: zipfile.ZipFile) -> Iterable[zipfile.ZipInfo]:
    for member in archive.infolist():
        path = PurePosixPath(member.filename)
        if member.is_dir() or path.suffix.lower() != ".py":
            continue
        if path.is_absolute() or ".." in path.parts or any(part in IGNORED_PARTS for part in path.parts):
            continue
        if member.file_size > 500_000:
            continue
        yield member


def candidate_from_archive(path: Path, year: str) -> Candidate | None:
    try:
        with zipfile.ZipFile(path) as archive:
            sources: list[str] = []
            for member in safe_python_members(archive):
                decoded = decode_source(archive.read(member))
                if decoded is not None:
                    sources.append(normalize_code(decoded))
    except (OSError, zipfile.BadZipFile, RuntimeError):
        return None

    if not sources:
        return None

    code = max(sources, key=lambda source: (len(source.splitlines()), len(source)))
    loc = len(code.splitlines())
    if not 50 <= loc <= 1_500:
        return None

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        try:
            tree = ast.parse(code)
            syntax_valid = True
        except SyntaxError:
            tree = None
            syntax_valid = False

    if not syntax_valid:
        return None

    digest = hashlib.sha256(code.encode("utf-8")).hexdigest()
    return Candidate(
        year,
        code,
        digest,
        syntax_valid,
        length_band(loc),
        complexity_band(tree),
    )


def select_stratified_calibration(
    by_year: dict[str, list[Candidate]],
    limit: int,
) -> list[Candidate]:
    candidates = [
        candidate
        for year_candidates in by_year.values()
        for candidate in year_candidates
    ]
    if len(candidates) < limit:
        raise ValueError(
            f"Requested {limit} calibration records, found {len(candidates)}"
        )

    available_years = {candidate.academic_year for candidate in candidates}
    available_lengths = {candidate.length_band for candidate in candidates}
    available_complexities = {candidate.complexity_band for candidate in candidates}
    required_lengths = {"short", "medium", "long"}
    required_complexities = {"low", "moderate", "high"}
    if not required_lengths.issubset(available_lengths):
        raise ValueError("Drive candidates do not span all calibration length bands")
    if not required_complexities.issubset(available_complexities):
        raise ValueError("Drive candidates do not span all calibration complexity bands")

    def strata(candidate: Candidate) -> set[tuple[str, str]]:
        return {
            ("year", candidate.academic_year),
            ("length", candidate.length_band),
            ("complexity", candidate.complexity_band),
        }

    uncovered = {
        *(("year", year) for year in available_years),
        *(("length", band) for band in required_lengths),
        *(("complexity", band) for band in required_complexities),
    }
    remaining = sorted(candidates, key=lambda candidate: candidate.code_sha256)
    selected: list[Candidate] = []
    while uncovered:
        if not remaining:
            raise ValueError(
                "Could not cover every calibration stratum; "
                "not enough distinct candidates"
            )
        best = max(
            remaining,
            key=lambda candidate: (
                len(strata(candidate) & uncovered),
                -int(candidate.code_sha256, 16),
            ),
        )
        covered = strata(best) & uncovered
        if not covered:
            raise ValueError("Could not cover every calibration stratum")
        selected.append(best)
        remaining.remove(best)
        uncovered -= covered

    counts: dict[tuple[str, str], int] = defaultdict(int)
    for candidate in selected:
        for stratum in strata(candidate):
            counts[stratum] += 1
    while len(selected) < limit:
        best = min(
            remaining,
            key=lambda candidate: (
                sum(counts[stratum] for stratum in strata(candidate)),
                max(counts[stratum] for stratum in strata(candidate)),
                candidate.code_sha256,
            ),
        )
        selected.append(best)
        remaining.remove(best)
        for stratum in strata(best):
            counts[stratum] += 1
    return selected


def select_drive_records(
    drive_root: Path,
    existing_hashes: set[str],
    limit: int,
    *,
    split: str,
) -> list[dict[str, object]]:
    by_year: dict[str, list[Candidate]] = {}
    for cohort_dir in sorted(path for path in drive_root.iterdir() if COHORT.match(path.name)):
        year = academic_year(cohort_dir.name)
        candidates: dict[str, Candidate] = {}
        for archive_path in sorted(cohort_dir.rglob("*.zip")):
            candidate = candidate_from_archive(archive_path, year)
            if candidate and candidate.code_sha256 not in existing_hashes:
                candidates.setdefault(candidate.code_sha256, candidate)
        by_year[year] = sorted(
            candidates.values(),
            key=lambda candidate: (not candidate.syntax_valid, candidate.code_sha256),
        )

    selected: list[Candidate] = []
    if split == "calibration":
        selected = select_stratified_calibration(by_year, limit)
    else:
        years = sorted(by_year)
        while len(selected) < limit:
            progressed = False
            for year in years:
                if by_year[year] and len(selected) < limit:
                    selected.append(by_year[year].pop(0))
                    progressed = True
            if not progressed:
                break

    if len(selected) != limit:
        raise ValueError(f"Requested {limit} Drive records, found {len(selected)}")

    counters: defaultdict[str, int] = defaultdict(int)
    records: list[dict[str, object]] = []
    for candidate in sorted(selected, key=lambda item: (item.academic_year, item.code_sha256)):
        start_year = candidate.academic_year.split("/", maxsplit=1)[0]
        counters[start_year] += 1
        prefix = "asp1-dz1" if split == "benchmark" else "calibration"
        records.append(
            make_record(
                sample_id=f"{prefix}-{start_year}-{counters[start_year]:03d}",
                code=candidate.code,
                academic_year=candidate.academic_year,
                source_kind="drive_archive",
                split=split,
            )
        )
    return records


def validate_records(records: list[dict[str, object]]) -> None:
    ids = [str(record["sample_id"]) for record in records]
    hashes = [str(record["code_sha256"]) for record in records]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate sample_id values detected")
    if len(hashes) != len(set(hashes)):
        raise ValueError("Duplicate code samples detected")
    for record in records:
        if record["annotation"] != {"status": "unlabeled", "ground_truth": None}:
            raise ValueError(f"Raw record {record['sample_id']} contains an annotation")
        metadata = record.get("metadata")
        if not isinstance(metadata, dict) or metadata.get("syntax_valid") is not True:
            raise ValueError(f"Raw record {record['sample_id']} is not syntax-valid")


def validate_disjoint_records(
    benchmark: list[dict[str, object]],
    calibration: list[dict[str, object]],
) -> None:
    benchmark_hashes = {str(record["code_sha256"]) for record in benchmark}
    calibration_hashes = {str(record["code_sha256"]) for record in calibration}
    overlap = benchmark_hashes & calibration_hashes
    if overlap:
        raise ValueError(
            f"Benchmark and calibration pools overlap by {len(overlap)} code hashes"
        )
    benchmark_ids = {str(record["sample_id"]) for record in benchmark}
    calibration_ids = {str(record["sample_id"]) for record in calibration}
    if benchmark_ids & calibration_ids:
        raise ValueError("Benchmark and calibration pools reuse sample identifiers")


def validate_calibration_pool(
    benchmark: list[dict[str, object]],
    calibration: list[dict[str, object]],
    *,
    expected_benchmark_size: int = 200,
    expected_calibration_size: int = 15,
) -> None:
    validate_records(benchmark)
    validate_records(calibration)
    validate_disjoint_records(benchmark, calibration)
    if len(benchmark) != expected_benchmark_size:
        raise ValueError(
            f"Frozen benchmark must contain exactly {expected_benchmark_size} programs, "
            f"got {len(benchmark)}"
        )
    if len(calibration) != expected_calibration_size:
        raise ValueError(
            f"Frozen calibration pool must contain exactly "
            f"{expected_calibration_size} programs, "
            f"got {len(calibration)}"
        )


def write_jsonl(records: list[dict[str, object]], output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="\n") as stream:
        for record in records:
            stream.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--legacy", type=Path, required=True)
    parser.add_argument("--drive-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--calibration-output", type=Path, required=True)
    parser.add_argument("--additional-samples", type=int, default=132)
    parser.add_argument("--calibration-samples", type=int, default=15)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    benchmark = recover_legacy_records(args.legacy)
    benchmark.extend(
        select_drive_records(
            args.drive_root,
            {str(record["code_sha256"]) for record in benchmark},
            args.additional_samples,
            split="benchmark",
        )
    )
    benchmark.sort(key=lambda record: str(record["sample_id"]))
    calibration = select_drive_records(
        args.drive_root,
        {str(record["code_sha256"]) for record in benchmark},
        args.calibration_samples,
        split="calibration",
    )
    calibration.sort(key=lambda record: str(record["sample_id"]))

    validate_calibration_pool(benchmark, calibration)

    write_jsonl(benchmark, args.output)
    write_jsonl(calibration, args.calibration_output)
    print(f"Wrote {len(benchmark)} benchmark records to {args.output}")
    print(
        f"Wrote {len(calibration)} disjoint calibration records "
        f"to {args.calibration_output}"
    )


if __name__ == "__main__":
    main()
