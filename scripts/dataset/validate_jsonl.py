"""Validate a raw benchmark dataset without external dependencies."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
from pathlib import Path

REQUIRED_KEYS = {
    "sample_id",
    "dataset_version",
    "language",
    "code",
    "code_sha256",
    "provenance",
    "metadata",
    "annotation",
}


def identities(path: Path) -> tuple[set[str], set[str], int]:
    ids: set[str] = set()
    hashes: set[str] = set()
    count = 0

    with path.open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, start=1):
            if not line.endswith("\n"):
                raise ValueError(f"Line {line_number}: missing newline terminator")
            record = json.loads(line)
            if set(record) != REQUIRED_KEYS:
                raise ValueError(f"Line {line_number}: unexpected top-level schema")
            if record["sample_id"] in ids:
                raise ValueError(f"Line {line_number}: duplicate sample_id")
            code = record["code"]
            if not isinstance(code, str):
                raise ValueError(f"Line {line_number}: code must be a string")
            digest = hashlib.sha256(code.encode("utf-8")).hexdigest()
            if record["code_sha256"] != digest:
                raise ValueError(f"Line {line_number}: code_sha256 does not match code")
            try:
                ast.parse(code)
            except SyntaxError as error:
                raise ValueError(
                    f"Line {line_number}: Python source is not syntax-valid"
                ) from error
            if digest in hashes:
                raise ValueError(f"Line {line_number}: duplicate code")
            if record["annotation"] != {"status": "unlabeled", "ground_truth": None}:
                raise ValueError(f"Line {line_number}: raw sample is already labeled")
            ids.add(record["sample_id"])
            hashes.add(digest)
            count += 1

    if count == 0:
        raise ValueError("Dataset is empty")
    return ids, hashes, count


def validate(path: Path) -> int:
    return identities(path)[2]


def validate_disjoint(first: Path, second: Path) -> None:
    first_ids, first_hashes, _ = identities(first)
    second_ids, second_hashes, _ = identities(second)
    duplicate_ids = first_ids & second_ids
    duplicate_hashes = first_hashes & second_hashes
    if duplicate_ids:
        raise ValueError(
            f"Dataset splits reuse {len(duplicate_ids)} sample identifiers"
        )
    if duplicate_hashes:
        raise ValueError(
            f"Dataset splits overlap by {len(duplicate_hashes)} code hashes"
        )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    parser.add_argument("--disjoint-with", type=Path)
    parser.add_argument("--expected-count", type=int)
    args = parser.parse_args()
    count = validate(args.path)
    if args.expected_count is not None and count != args.expected_count:
        raise ValueError(
            f"Expected {args.expected_count} records in {args.path}, found {count}"
        )
    if args.disjoint_with is not None:
        validate_disjoint(args.path, args.disjoint_with)
    print(f"Valid JSONL: {count} unique, unlabeled records")


if __name__ == "__main__":
    main()
