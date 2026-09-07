from __future__ import annotations

import json
from pathlib import Path

from src.reviewer.schemas import REFERENCE_SCHEMA_VERSION
from src.reviewer.schemas.reference import (
    ADJUDICATOR_PROMPT_VERSION,
    ANNOTATION_GUIDELINE_VERSION,
    CRITIC_PROMPT_VERSION,
    REFERENCE_PROMPT_VERSION,
)


ROOT = Path(__file__).resolve().parents[1]


def test_post_pilot_versions_are_frozen_without_structural_schema_bump():
    assert REFERENCE_SCHEMA_VERSION == "reference-annotation-v1.0.0"
    assert ANNOTATION_GUIDELINE_VERSION == "annotation-guidelines-v1.1.0"
    assert REFERENCE_PROMPT_VERSION == "reference-proposal-v1.1.0"
    assert CRITIC_PROMPT_VERSION == "reference-critic-v1.1.0"
    assert ADJUDICATOR_PROMPT_VERSION == "reference-adjudicator-v1.1.0"


def test_current_reference_prompts_contain_all_post_pilot_guardrails():
    for name in ("teacher", "critic", "adjudicator"):
        prompt = (
            ROOT
            / "data"
            / "dataset"
            / "prompts"
            / "frozen-v1.1"
            / f"{name}_v1_1.txt"
        ).read_text(encoding="utf-8")
        assert "v1.1.0" in prompt
        assert "internal" in prompt
        assert "contract" in prompt
        assert "no-op" in prompt
        assert "Cosmetic output" in prompt
        assert "re-entry" in prompt
        assert "medium" in prompt


def test_historical_pilot_prompts_remain_for_provenance():
    expected = {
        "teacher_v1_0.txt": "reference-proposal-v1.0.0",
        "critic_v1_0.txt": "reference-critic-v1.0.0",
        "adjudicator_v1_0.txt": "reference-adjudicator-v1.0.0",
    }
    for filename, version in expected.items():
        content = (
            ROOT
            / "data"
            / "dataset"
            / "prompts"
            / "pilot-v1.0"
            / filename
        ).read_text(encoding="utf-8")
        assert content.startswith(f"PROMPT VERSION: {version}")


def test_committed_reference_examples_use_current_guideline_and_prompts():
    for path in (ROOT / "examples" / "reference-annotations").glob("*.json"):
        reference = json.loads(path.read_text(encoding="utf-8"))
        assert reference["guideline_version"] == ANNOTATION_GUIDELINE_VERSION
        assert (
            reference["provenance"]["teacher_proposal"]["prompt_version"]
            == REFERENCE_PROMPT_VERSION
        )
        assert (
            reference["provenance"]["critic_review"]["prompt_version"]
            == CRITIC_PROMPT_VERSION
        )


def test_calibration_report_contains_only_aggregate_freeze_outcomes():
    report = (
        ROOT / "docs" / "methodology" / "calibration-freeze-v1.1.md"
    ).read_text(encoding="utf-8")
    for aggregate in (
        "Sol proposed issues | 24",
        "Opus confirmed | 22",
        "Opus revised | 2",
        "Opus omissions added | 15",
        "Gemini accepted | 5",
        "39",
    ):
        assert aggregate in report
    assert "No private sample identifier" in report
