"""Move legacy private dataset artifacts into the canonical split layout."""

from __future__ import annotations

import argparse
import hashlib
from datetime import date
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATASET_ROOT = REPOSITORY_ROOT / "data" / "dataset"

CANONICAL_MOVES = {
    "annotations/teacher-proposals-v1.jsonl": (
        "annotation-stages/benchmark/teacher-proposals-v1.jsonl"
    ),
    "annotations/critic-reviews-v1.jsonl": (
        "annotation-stages/benchmark/critic-reviews-v1.jsonl"
    ),
    "annotations/adjudication-reviews-v1.jsonl": (
        "annotation-stages/benchmark/adjudication-reviews-v1.jsonl"
    ),
    "annotations/calibration-teacher-proposals-v1.jsonl": (
        "annotation-stages/calibration/teacher-proposals-v1.jsonl"
    ),
    "annotations/calibration-critic-reviews-v1.jsonl": (
        "annotation-stages/calibration/critic-reviews-v1.jsonl"
    ),
    "annotations/calibration-adjudication-reviews-v1.jsonl": (
        "annotation-stages/calibration/adjudication-reviews-v1.jsonl"
    ),
    "annotations/teacher-proposals-v1-summary.json": (
        "summaries/benchmark/teacher-proposals-v1-summary.json"
    ),
    "annotations/critic-reviews-v1-summary.json": (
        "summaries/benchmark/critic-reviews-v1-summary.json"
    ),
    "annotations/adjudication-reviews-v1-summary.json": (
        "summaries/benchmark/adjudication-reviews-v1-summary.json"
    ),
    "annotations/calibration-teacher-proposals-v1-summary.json": (
        "summaries/calibration/teacher-proposals-v1-summary.json"
    ),
    "annotations/calibration-critic-reviews-v1-summary.json": (
        "summaries/calibration/critic-reviews-v1-summary.json"
    ),
    "annotations/calibration-adjudication-reviews-v1-summary.json": (
        "summaries/calibration/adjudication-reviews-v1-summary.json"
    ),
    "adjudicated/reference-v1.jsonl": (
        "reference/benchmark/reference-v1.jsonl"
    ),
    "adjudicated/reference-v1-summary.json": (
        "reference/benchmark/reference-v1-summary.json"
    ),
    "adjudicated/calibration-reference-v1.1.jsonl": (
        "reference/calibration/reference-v1.1.jsonl"
    ),
    "adjudicated/calibration-reference-v1.1-summary.json": (
        "reference/calibration/reference-v1.1-summary.json"
    ),
}

CANONICAL_EXISTING = {
    "raw/samples.jsonl",
    "calibration/samples.jsonl",
    "calibration/few_shot_examples.jsonl",
    "token_census/token-census-v1.json",
}

LEGACY_PRIVATE_DIRECTORIES = (
    "annotations",
    "adjudicated",
    "human_audit",
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def move_verified(source: Path, destination: Path, *, dry_run: bool) -> None:
    if destination.exists():
        raise FileExistsError(
            f"refusing to overwrite existing destination: {destination}"
        )
    before = sha256(source)
    print(f"{'WOULD MOVE' if dry_run else 'MOVE'} {source} -> {destination}")
    if dry_run:
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    source.replace(destination)
    after = sha256(destination)
    if after != before:
        raise RuntimeError(
            f"hash changed while moving {source} to {destination}"
        )
    print(f"  sha256={after}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Move canonical merged annotation artifacts into split folders and "
            "archive all remaining legacy private work without deleting it."
        )
    )
    parser.add_argument(
        "--dataset-root",
        type=Path,
        default=DEFAULT_DATASET_ROOT,
        help="Dataset root; defaults to data/dataset in this repository.",
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--archive-label",
        default=f"legacy-layout-{date.today():%Y%m%d}",
        help="Directory name created beneath internal/archive.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    root = args.dataset_root.resolve()
    if not root.is_dir():
        raise SystemExit(f"dataset root does not exist: {root}")
    label = Path(args.archive_label)
    if (
        label.is_absolute()
        or len(label.parts) != 1
        or args.archive_label in {"", ".", ".."}
    ):
        raise SystemExit(
            "--archive-label must be one nonempty directory name beneath "
            "data/dataset/internal/archive"
        )

    moved_sources: set[Path] = set()
    for legacy_relative, canonical_relative in CANONICAL_MOVES.items():
        source = root / legacy_relative
        if not source.is_file():
            continue
        move_verified(
            source,
            root / canonical_relative,
            dry_run=args.dry_run,
        )
        moved_sources.add(source)

    archive_base = (root / "internal" / "archive").resolve()
    archive_root = (archive_base / label).resolve()
    if archive_root.parent != archive_base:
        raise SystemExit("--archive-label escapes the private archive boundary")
    for directory_name in LEGACY_PRIVATE_DIRECTORIES:
        legacy_root = root / directory_name
        if not legacy_root.is_dir():
            continue
        for source in sorted(path for path in legacy_root.rglob("*") if path.is_file()):
            if source in moved_sources or source.name == ".gitkeep":
                continue
            relative = source.relative_to(root)
            move_verified(
                source,
                archive_root / relative,
                dry_run=args.dry_run,
            )

    for directory_name in ("raw", "calibration"):
        legacy_root = root / directory_name
        if not legacy_root.is_dir():
            continue
        for source in sorted(path for path in legacy_root.rglob("*") if path.is_file()):
            relative = source.relative_to(root).as_posix()
            if relative in CANONICAL_EXISTING or source.name == ".gitkeep":
                continue
            move_verified(
                source,
                archive_root / source.relative_to(root),
                dry_run=args.dry_run,
            )

    print("Private dataset reorganization completed without deleting files.")


if __name__ == "__main__":
    main()
