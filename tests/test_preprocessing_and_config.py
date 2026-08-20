from __future__ import annotations

import csv
import json
from pathlib import Path

import yaml

from scripts.export_schemas import export
from src.reviewer.config import ExperimentConfig
from src.reviewer.experiment import run_experiment
from src.reviewer.preprocessing.context_reduction import preprocess_context_reduction
from src.reviewer.reviewer import ReviewRun
from src.reviewer.schemas import ReviewResult


ROOT = Path(__file__).resolve().parents[1]


def test_context_reduction_preserves_original_coordinates():
    code = "\n".join(
        [
            "import os",
            "",
            "def useful():",
            "    return 1",
            "",
            "print('demo')",
        ]
    )
    reduced = preprocess_context_reduction(code)
    assert "   1| import os" in reduced
    assert "   3| def useful():" in reduced
    assert "   4|     return 1" in reduced
    assert "print('demo')" not in reduced


def test_committed_experiment_configs_follow_manageable_design():
    configs = {
        path.name: ExperimentConfig.model_validate(yaml.safe_load(path.read_text()))
        for path in (ROOT / "experiments" / "configs").glob("*.yaml")
    }
    assert len(configs["rq1_model_comparison.yaml"].variants) == 3
    assert len(configs["rq2_zero_vs_few.yaml"].variants) == 6
    assert len(configs["rq3_raw_vs_static.yaml"].variants) == 6
    assert len(configs["ablation_context_reduction.yaml"].variants) == 2


def test_committed_json_schemas_are_current():
    export(ROOT / "schemas", check=True)


def test_experiment_persists_metrics_and_private_prediction_records(
    tmp_path: Path,
    monkeypatch,
):
    config = yaml.safe_load(
        (ROOT / "experiments" / "configs" / "rq1_model_comparison.yaml").read_text()
    )
    config.update(
        {
            "samples_path": str(ROOT / "data" / "samples"),
            "references_path": str(ROOT / "data" / "reference_annotations"),
            "output_csv": str(tmp_path / "metrics.csv"),
            "output_jsonl": str(tmp_path / "predictions.jsonl"),
        }
    )
    config_path = tmp_path / "experiment.yaml"
    config_path.write_text(yaml.safe_dump(config), encoding="utf-8")

    class FakeClient:
        def ensure_model(self, model: str) -> str:
            return f"digest-{model}"

    empty = ReviewResult.model_validate(
        {
            "schema_version": "review-prediction-v1.0.0",
            "issues": [],
            "quality_findings": [],
        }
    )

    def fake_run_review(**_kwargs) -> ReviewRun:
        return ReviewRun(
            result=empty,
            raw_output=empty.model_dump_json(),
            json_valid=True,
            schema_valid=True,
            latency_s=0.1,
            prompt_tokens=10,
            completion_tokens=5,
            completion_tokens_per_second=50.0,
        )

    monkeypatch.setattr("src.reviewer.experiment.OllamaClient", FakeClient)
    monkeypatch.setattr("src.reviewer.experiment.run_review", fake_run_review)
    run_experiment(str(config_path))

    with (tmp_path / "metrics.csv").open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    records = [
        json.loads(line)
        for line in (tmp_path / "predictions.jsonl").read_text().splitlines()
    ]
    assert len(rows) == 9
    assert len(records) == 9
    assert rows[0]["model_digest"].startswith("digest-")
    assert records[0]["prediction"] == empty.model_dump(mode="json")
