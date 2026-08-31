"""Export deterministic JSON Schema artifacts for every frozen contract."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT))

from src.reviewer.config import ExperimentConfig, PrimaryAnalysisViews
from src.reviewer.schemas import (
    AdjudicationReview,
    CompactFewShotExemplar,
    CriticReview,
    ExperimentLock,
    MatchAdjudicationRecord,
    ReviewResult,
    RunManifest,
    RunRecord,
    TeacherProposal,
    TokenCensus,
    VSCodeReviewViewModel,
)
from src.reviewer.schemas.reference import ReferenceAnnotation


SCHEMAS = {
    "review-prediction-v1.schema.json": ReviewResult,
    "reference-annotation-v1.schema.json": ReferenceAnnotation,
    "teacher-proposal-v1.schema.json": TeacherProposal,
    "critic-review-v1.schema.json": CriticReview,
    "adjudication-review-v1.schema.json": AdjudicationReview,
    "vscode-review-view-v1.schema.json": VSCodeReviewViewModel,
    "experiment-config-v1.schema.json": ExperimentConfig,
    "primary-analysis-views-v1.schema.json": PrimaryAnalysisViews,
    "experiment-lock-v1.schema.json": ExperimentLock,
    "few-shot-exemplar-v1.schema.json": CompactFewShotExemplar,
    "run-manifest-v1.schema.json": RunManifest,
    "run-record-v1.schema.json": RunRecord,
    "match-adjudication-v1.schema.json": MatchAdjudicationRecord,
    "token-census-v1.schema.json": TokenCensus,
}


def rendered_schemas() -> dict[str, str]:
    return {
        filename: json.dumps(
            model.model_json_schema(),
            indent=2,
            sort_keys=True,
        )
        + "\n"
        for filename, model in SCHEMAS.items()
    }


def export(output_dir: Path, *, check: bool) -> None:
    expected = rendered_schemas()
    if check:
        stale = [
            filename
            for filename, content in expected.items()
            if not (output_dir / filename).exists()
            or (output_dir / filename).read_text(encoding="utf-8") != content
        ]
        if stale:
            raise SystemExit(f"Stale or missing JSON Schema artifacts: {', '.join(stale)}")
        return

    output_dir.mkdir(parents=True, exist_ok=True)
    for filename, content in expected.items():
        (output_dir / filename).write_text(content, encoding="utf-8", newline="\n")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=Path("schemas"))
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    export(args.output_dir, check=args.check)


if __name__ == "__main__":
    main()
