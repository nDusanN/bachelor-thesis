from __future__ import annotations

import json
import stat
from pathlib import Path

import pytest
import yaml

from scripts.export_schemas import export
from src.reviewer.analysis import analyze_run
from src.reviewer.config import ExperimentConfig
from src.reviewer.estimation import estimate_execution_time
from src.reviewer.experiment import run_experiment
from src.reviewer.hardware import hardware_feasibility_report
from src.reviewer.ollama_client import (
    OllamaModel,
    OllamaPlacement,
    OllamaResponse,
)
from src.reviewer.preprocessing.context_reduction import preprocess_context_reduction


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
    assert len(configs["smoke.yaml"].variants) == 3
    assert configs["hardware_benchmark.yaml"].sample_selection == "length_stratified"
    assert configs["stability_subset.yaml"].execution.repetitions == 3
    for config in configs.values():
        assert config.model_slots.model_1 == "${OLLAMA_MODEL_1}"
        assert all("qwen" not in value for value in config.model_slots.model_dump().values())


def test_committed_json_schemas_are_current():
    export(ROOT / "schemas", check=True)


def test_experiment_persists_metrics_and_private_prediction_records(
    tmp_path: Path,
):
    config = yaml.safe_load(
        (ROOT / "experiments" / "configs" / "smoke.yaml").read_text()
    )
    config.update(
        {
            "samples_path": str(ROOT / "data" / "samples"),
            "references_path": str(ROOT / "data" / "reference_annotations"),
            "output_dir": str(tmp_path / "run"),
            "model_slots": {
                "model_1": "fake-one:latest",
                "model_2": "fake-two:latest",
                "model_3": "fake-three:latest",
            },
        }
    )
    config_path = tmp_path / "experiment.yaml"
    config_path.write_text(yaml.safe_dump(config), encoding="utf-8")

    class FakeClient:
        timeout = 30.0

        def __init__(self):
            self.chat_calls = 0

        def version(self) -> str:
            return "0.11.0-test"

        def inspect_model(self, model: str) -> OllamaModel:
            return OllamaModel(
                name=model,
                digest=f"digest-{model}",
                size=123,
                modified_at="2026-08-30T12:00:00Z",
                family="test",
                parameter_size="1B",
                quantization_level="Q4",
                context_length=16_384,
            )

        def chat_json(self, *_args, **_kwargs) -> OllamaResponse:
            self.chat_calls += 1
            model = _args[0]
            content = json.dumps(
                {
                    "schema_version": "review-prediction-v1.0.0",
                    "issues": [],
                    "quality_findings": [],
                }
            )
            return OllamaResponse(
                content=content,
                prompt_eval_count=10,
                eval_count=5,
                total_duration_s=0.1,
                eval_duration_s=0.1,
                load_duration_s=0.01,
                prompt_eval_duration_s=0.02,
                done_reason="stop",
                attempts=1,
                placement=OllamaPlacement(
                    model=model,
                    digest=f"digest-{model}",
                    size_bytes=100,
                    size_vram_bytes=100,
                    context_length=8192,
                ),
            )

    client = FakeClient()
    outcome = run_experiment(
        config_path,
        client=client,
        allow_dirty=True,
    )
    run_dir = tmp_path / "run"
    assert outcome.summary is not None
    assert outcome.summary.final_metrics_ready
    assert client.chat_calls == 12  # 3 warmups + 3 samples x 3 models

    manifest = json.loads((run_dir / "manifest.json").read_text())
    records = [
        json.loads(line)
        for line in (run_dir / "records.jsonl").read_text().splitlines()
    ]
    assert len(records) == 12
    assert sum(record["status"] == "warmup" for record in records) == 3
    assert all(
        record["response"]["raw_response"]
        for record in records
        if record["response"] is not None
    )
    assert manifest["models"][0]["digest"].startswith("digest-")
    assert stat.S_IMODE((run_dir / "manifest.json").stat().st_mode) == 0o444
    analysis = analyze_run(run_dir, resamples=1_000)
    assert len(analysis["variant_summaries"]) == 3
    estimate = estimate_execution_time(run_dir, [config_path])
    assert estimate["total_estimated_p50_seconds"] == pytest.approx(1.2)
    assert estimate["total_estimated_p90_seconds"] == pytest.approx(1.2)
    hardware = hardware_feasibility_report([run_dir, run_dir])
    assert hardware["conditions_match"]

    resumed = run_experiment(
        config_path,
        client=client,
        allow_dirty=True,
        resume=True,
    )
    assert resumed.manifest is not None
    assert resumed.manifest.manifest_id == outcome.manifest.manifest_id
    assert client.chat_calls == 12
