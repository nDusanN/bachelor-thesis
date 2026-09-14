#!/usr/bin/env python3
"""Generate the pre-freeze model-specific prompt token census."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT))

from src.reviewer.token_census import (  # noqa: E402
    DEFAULT_TOKEN_CENSUS_PATH,
)
from src.reviewer.token_census_generation import generate_token_census


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output",
        type=Path,
        default=REPOSITORY_ROOT / DEFAULT_TOKEN_CENSUS_PATH,
    )
    parser.add_argument(
        "--progress",
        type=Path,
        default=REPOSITORY_ROOT
        / "experiments/results/token-census-progress.json",
    )
    args = parser.parse_args()
    census = generate_token_census(args.output, args.progress)
    excluded = sum(not entry.eligible for entry in census.entries)
    print(
        f"token census complete: entries={len(census.entries)}, "
        f"excluded={excluded}, output={args.output}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
