"""Consolidate private annotation-stage JSONL into frozen references."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPOSITORY_ROOT))

from src.reviewer.annotation import ConsolidationError, consolidate_jsonl_files
from src.reviewer.schemas.reference import (
    AnnotatorIdentity,
    AnnotatorKind,
    AnnotatorRole,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Fail-closed consolidation of TeacherProposal, CriticReview, and "
            "optional AdjudicationReview JSONL."
        )
    )
    parser.add_argument("--samples", type=Path, required=True)
    parser.add_argument("--teacher-proposals", type=Path, required=True)
    parser.add_argument("--critic-reviews", type=Path, required=True)
    parser.add_argument("--adjudication-reviews", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--expected-count", type=int, required=True)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument(
        "--allow-pilot-v1",
        action="store_true",
        help=(
            "Allow historical v1.0.0 stage prompts for the completed calibration "
            "pilot. Never use this for the 200-sample pass."
        ),
    )
    parser.add_argument("--teacher-name", default="GPT-5.6 Sol")
    parser.add_argument("--teacher-model", default="gpt-5.6-sol")
    parser.add_argument("--critic-name", default="Claude Opus")
    parser.add_argument("--critic-model", default="claude-opus-5")
    parser.add_argument("--adjudicator-name", default="Gemini")
    parser.add_argument(
        "--adjudicator-model",
        default="gemini-model-not-recorded",
        help=(
            "Exact Gemini identifier. The calibration artifacts did not record it, "
            "so the default is an explicit non-fabricated sentinel."
        ),
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    try:
        summary = consolidate_jsonl_files(
            samples_path=args.samples,
            proposals_path=args.teacher_proposals,
            critics_path=args.critic_reviews,
            adjudications_path=args.adjudication_reviews,
            output_path=args.output,
            expected_count=args.expected_count,
            overwrite=args.overwrite,
            allow_pilot_v1=args.allow_pilot_v1,
            teacher_actor=AnnotatorIdentity(
                role=AnnotatorRole.TEACHER,
                kind=AnnotatorKind.LLM,
                name=args.teacher_name,
                model_identifier=args.teacher_model,
            ),
            critic_actor=AnnotatorIdentity(
                role=AnnotatorRole.CRITIC,
                kind=AnnotatorKind.LLM,
                name=args.critic_name,
                model_identifier=args.critic_model,
            ),
            adjudicator_actor=AnnotatorIdentity(
                role=AnnotatorRole.ADJUDICATOR,
                kind=AnnotatorKind.LLM,
                name=args.adjudicator_name,
                model_identifier=args.adjudicator_model,
            ),
        )
    except ConsolidationError as error:
        raise SystemExit(f"Consolidation failed: {error}") from error
    print(json.dumps(summary.__dict__, sort_keys=True))


if __name__ == "__main__":
    main()
