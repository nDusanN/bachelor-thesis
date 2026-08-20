"""Validate the raw thesis dataset without external dependencies."""

from __future__ import annotations

import argparse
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


def validate(path: Path) -> int:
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
            if record["code_sha256"] in hashes:
                raise ValueError(f"Line {line_number}: duplicate code")
            if record["annotation"] != {"status": "unlabeled", "ground_truth": None}:
                raise ValueError(f"Line {line_number}: raw sample is already labeled")
            ids.add(record["sample_id"])
            hashes.add(record["code_sha256"])
            count += 1

    if count == 0:
        raise ValueError("Dataset is empty")
    return count


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    count = validate(args.path)
    print(f"Valid JSONL: {count} unique, unlabeled records")


if __name__ == "__main__":
    main()
