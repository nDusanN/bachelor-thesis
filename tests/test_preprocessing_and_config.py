from __future__ import annotations

import json
import stat
from dataclasses import replace
from pathlib import Path

import pytest
import yaml

from scripts.export_schemas import export
from src.reviewer.analysis import (
    _question_view,
    _research_question_views,
    analyze_run,
)
from src.reviewer.artifacts import RunArtifactStore
from src.reviewer.config import (
    ExperimentConfig,
    ResearchQuestionView,
    load_primary_analysis_views,
)
from src.reviewer.estimation import estimate_execution_time
from src.reviewer.experiment import run_experiment
from src.reviewer.hardware import hardware_feasibility_report
from src.reviewer.ollama_client import (
    OllamaModel,
    OllamaPlacement,
    OllamaResponse,
)
from src.reviewer.preflight import (
    _context_exclusions,
    _request_snapshot,
    build_schedule,
)
from src.reviewer.preprocessing.context_reduction import preprocess_context_reduction
from src.reviewer.reviewer import prepare_review
from src.reviewer.dataset import load_samples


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
    primary = configs["primary_matrix.yaml"]
    assert len(primary.variants) == 9
    assert len(
        {
            (variant.model_slot, variant.preprocess, variant.prompt)
            for variant in primary.variants
        }
    ) == 9
    assert sum(variant.name.endswith("_baseline") for variant in primary.variants) == 3
    assert not any(
        (ROOT / "experiments" / "configs" / name).exists()
        for name in (
            "rq1_model_comparison.yaml",
            "rq2_zero_vs_few.yaml",
            "rq3_raw_vs_static.yaml",
        )
    )
    assert len(configs["ablation_context_reduction.yaml"].variants) == 2
    assert len(configs["smoke.yaml"].variants) == 3
    assert configs["hardware_benchmark.yaml"].sample_selection == "length_stratified"
    assert configs["stability_subset.yaml"].execution.repetitions == 3
    for name in (
        "primary_matrix.yaml",
        "stability_subset.yaml",
        "ablation_context_reduction.yaml",
    ):
        assert configs[name].execution.continue_after_task_failure
        assert (
            configs[name].token_census_path
            == "data/dataset/token_census/token-census-v1.json"
        )
    assert configs[
        "hardware_benchmark.yaml"
    ].diagnostic_context_overflow_bands == ["long"]
    assert configs["hardware_benchmark.yaml"].allow_diagnostic_output_failures
    assert not configs["smoke.yaml"].allow_diagnostic_output_failures
    for config in configs.values():
        assert config.model_slots.model_1 == "${OLLAMA_MODEL_1}"
        assert all("qwen" not in value for value in config.model_slots.model_dump().values())
    views = load_primary_analysis_views(
        ROOT / "experiments/views/primary-matrix-views-v1.yaml"
    )
    assert set(views.views) == {"RQ1", "RQ2", "RQ3"}
    assert all(
        contrast.second.endswith("_baseline")
        for contrast in views.views["RQ2"].contrasts
    )
    assert all(
        contrast.second.endswith("_baseline")
        for contrast in views.views["RQ3"].contrasts
    )
    assert sum(len(view.contrasts) for view in views.views.values()) == 9


def test_primary_context_exclusions_are_condition_specific():
    config = ExperimentConfig.model_validate(
        yaml.safe_load(
            (ROOT / "experiments/configs/primary_matrix.yaml").read_text(
                encoding="utf-8"
            )
        )
    )
    sample = load_samples(
        ROOT / "examples/python-samples",
        ROOT / "examples/reference-annotations",
    )[0]
    valid = prepare_review(
        sample.code,
        preprocess="raw",
        prompt="zero_shot",
    )
    prepared = {
        (variant.name, sample.sample_id): valid for variant in config.variants
    }
    prepared[("model_1_few", sample.sample_id)] = replace(
        valid,
        excluded=True,
        exclusion_reason="test overflow",
    )
    exclusions = _context_exclusions(config, [sample], prepared)
    assert exclusions == {
        ("model_1_few", sample.sample_id): (
            "direct context exclusion: test overflow"
        )
    }


def test_primary_schedule_acquires_each_unique_condition_once_per_sample():
    config = ExperimentConfig.model_validate(
        yaml.safe_load(
            (ROOT / "experiments/configs/primary_matrix.yaml").read_text(
                encoding="utf-8"
            )
        )
    )
    samples = load_samples(
        ROOT / "examples/python-samples",
        ROOT / "examples/reference-annotations",
    )[:2]
    prepared = {
        sample.sample_id: prepare_review(
            sample.code,
            preprocess="raw",
            prompt="zero_shot",
        )
        for sample in samples
    }
    requests = {
        (variant.name, sample.sample_id): _request_snapshot(
            sample,
            variant,
            prepared[sample.sample_id],
        )
        for variant in config.variants
        for sample in samples
    }
    model_tags, _ = config.model_slots.resolve(
        config.used_model_slots,
        require_resolved=False,
        environ={},
    )
    schedule = build_schedule(
        config,
        samples,
        requests,
        model_tags,
        exclusions={},
    )
    measured = [task for task in schedule if task.kind == "measured"]
    assert len(schedule) == 9 + 9 * len(samples)
    assert len(measured) == 9 * len(samples)
    assert len(
        {
            (task.variant, task.sample_id, task.repetition)
            for task in measured
        }
    ) == len(measured)


def test_primary_preflight_validates_analysis_views_before_inference(
    tmp_path: Path,
):
    raw = yaml.safe_load(
        (ROOT / "experiments/configs/primary_matrix.yaml").read_text(
            encoding="utf-8"
        )
    )
    raw["analysis_views_path"] = str(tmp_path / "missing-views.yaml")
    config_path = tmp_path / "primary.yaml"
    config_path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    with pytest.raises(FileNotFoundError):
        from src.reviewer.preflight import preflight_experiment

        preflight_experiment(config_path, online=False)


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
            "samples_path": str(ROOT / "examples" / "python-samples"),
            "references_path": str(
                ROOT / "examples" / "reference-annotations"
            ),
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
    assert analysis["eligibility_coverage"]["excluded_measured_tasks"] == 0
    assert all(
        coverage["scheduled_measured"] == coverage["included_measured"]
        for coverage in analysis["eligibility_coverage"]["by_variant"].values()
    )
    estimate = estimate_execution_time(run_dir, [config_path])
    assert estimate["total_estimated_p50_seconds"] == pytest.approx(1.2)
    assert estimate["total_estimated_p90_seconds"] == pytest.approx(1.2)
    hardware = hardware_feasibility_report([run_dir, run_dir])
    assert hardware["conditions_match"]

    stored = RunArtifactStore(run_dir)
    manifest_model = stored.load_manifest()
    measured = [
        record
        for record in stored.ordered_records(manifest_model)
        if record.task.included_in_metrics
    ]
    by_variant = {
        variant: [record for record in measured if record.task.variant == variant]
        for variant in ("smoke_model_1", "smoke_model_2")
    }
    removed_sample = by_variant["smoke_model_2"].pop().task.sample_id
    view = _question_view(
        "RQ2",
        ResearchQuestionView(
            common_subset="contrast",
            variants=["smoke_model_1", "smoke_model_2"],
            contrasts=[
                {
                    "name": "treatment_vs_baseline",
                    "first": "smoke_model_2",
                    "second": "smoke_model_1",
                }
            ],
        ),
        by_variant=by_variant,
        attempts_by_variant=by_variant,
        selected_sample_ids={
            sample.sample_id
            for sample in manifest_model.dataset.samples
            if sample.selected
        },
        resamples=1_000,
        seed=5,
    )
    contrast = view["contrasts"][0]
    assert contrast["common_sample_count"] == 2
    assert contrast["excluded_from_common_sample_ids"] == [removed_sample]

    source_records = [
        record
        for record in measured
        if record.task.variant == "smoke_model_1"
    ]
    views = load_primary_analysis_views(
        ROOT / "experiments/views/primary-matrix-views-v1.yaml"
    )
    primary_names = {
        variant
        for view_spec in views.views.values()
        for variant in view_spec.variants
    }
    primary_config = ExperimentConfig.model_validate(
        yaml.safe_load(
            (ROOT / "experiments/configs/primary_matrix.yaml").read_text(
                encoding="utf-8"
            )
        )
    )
    primary_manifest = manifest_model.model_copy(
        update={"config": primary_config.model_dump(mode="json")}
    )
    primary_views = _research_question_views(
        primary_manifest,
        by_variant={name: list(source_records) for name in primary_names},
        attempts_by_variant={
            name: list(source_records) for name in primary_names
        },
        resamples=1_000,
        seed=7,
    )
    assert set(primary_views) == {"RQ1", "RQ2", "RQ3"}
    assert all(view_output["holm_family_size"] == 9 for view_output in primary_views.values())
    assert all(
        contrast_output["common_sample_count"] == 3
        for view_output in primary_views.values()
        for contrast_output in view_output["contrasts"]
    )

    resumed = run_experiment(
        config_path,
        client=client,
        allow_dirty=True,
        resume=True,
    )
    assert resumed.manifest is not None
    assert resumed.manifest.manifest_id == outcome.manifest.manifest_id
    assert client.chat_calls == 12
