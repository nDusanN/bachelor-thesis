#!/usr/bin/env python3
"""Create or reuse one persistent absolute GPU stop deadline."""

from __future__ import annotations

import argparse
import os
import time
from pathlib import Path


def _read_deadline(path: Path) -> int:
    value = path.read_text(encoding="utf-8").strip()
    if not value.isdigit() or int(value) <= 0:
        raise ValueError(f"invalid persisted stop deadline: {path}")
    return int(value)


def ensure_deadline(
    path: Path,
    max_seconds: int,
    *,
    now: int | None = None,
) -> tuple[int, int]:
    """Create once; subsequent arms only consume the original time window."""

    if not 1 <= max_seconds <= 24 * 60 * 60:
        raise ValueError("max seconds must be between 1 and 86400")
    current = int(time.time()) if now is None else now
    path.parent.mkdir(parents=True, exist_ok=True)
    deadline = current + max_seconds
    try:
        descriptor = os.open(
            path,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL,
            0o600,
        )
    except FileExistsError:
        deadline = _read_deadline(path)
    else:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(f"{deadline}\n")
            stream.flush()
            os.fsync(stream.fileno())
        directory = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    return deadline, max(0, deadline - current)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--path", type=Path, required=True)
    parser.add_argument("--max-seconds", type=int, required=True)
    args = parser.parse_args()
    deadline, remaining = ensure_deadline(args.path, args.max_seconds)
    print(deadline, remaining)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
