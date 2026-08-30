"""Create, verify, or finalize the machine-verifiable experiment lock."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT))

from src.reviewer.artifacts import atomic_write_text
from src.reviewer.experiment_lock import (
    DEFAULT_LOCK_PATH,
    create_lock_template,
    finalize_experiment_lock,
    load_experiment_lock,
    refresh_lock_template,
    resolve_lock_inputs,
    verify_experiment_lock,
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "operation",
        choices=(
            "create-template",
            "refresh-template",
            "resolve-inputs",
            "verify",
            "finalize",
        ),
    )
    parser.add_argument("--path", type=Path, default=DEFAULT_LOCK_PATH)
    parser.add_argument("--allow-unresolved", action="store_true")
    parser.add_argument(
        "--experiment-version",
        default="thesis-experiment-v1.2.0",
    )
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    if args.operation == "create-template":
        lock = create_lock_template(args.experiment_version)
        atomic_write_text(
            args.path,
            lock.model_dump_json(indent=2) + "\n",
            exclusive=not args.overwrite,
        )
    elif args.operation == "refresh-template":
        lock = refresh_lock_template(
            args.path,
            experiment_version=args.experiment_version,
        )
    elif args.operation == "resolve-inputs":
        lock = resolve_lock_inputs(args.path)
    elif args.operation == "finalize":
        lock = finalize_experiment_lock(args.path)
    else:
        lock = load_experiment_lock(args.path)
        verify_experiment_lock(
            lock,
            require_frozen=not args.allow_unresolved,
        )
    unresolved = ", ".join(lock.unresolved_fields) or "none"
    print(
        f"{lock.experiment_version}: status={lock.status}; "
        f"unresolved={unresolved}"
    )


if __name__ == "__main__":
    main()
