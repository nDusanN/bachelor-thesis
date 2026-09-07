from __future__ import annotations

import json
import hashlib
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from pydantic import ValidationError

from src.reviewer.analysis import analyze_run
from src.reviewer.artifacts import RunArtifactStore
from src.reviewer.artifacts import atomic_write_text
from src.reviewer.experiment import (
    CONTINUABLE_TASK_FAILURES,
    ExperimentRunError,
    _response_snapshot,
    _is_diagnostic_output_failure,
    run_experiment,
)
from src.reviewer.ollama_client import (
    OllamaContextOverflowError,
    OllamaModel,
    OllamaPlacement,
    OllamaResponse,
    OllamaTransportError,
)
from src.reviewer.hardware import validate_hardware_smoke_run
from src.reviewer.preflight import preflight_experiment
from src.reviewer.preflight import _selected_samples
from src.reviewer.preprocessing.static_analysis import (
    StaticAnalysisError,
    preprocess_static_analysis,
)
from src.reviewer.reviewer import prepare_review, run_prepared_review
from src.reviewer.config import DecodingSettings
from src.reviewer.config import load_experiment_config
from src.reviewer.dataset import Sample, load_samples
from src.reviewer.schemas.reference import LengthBand
from src.reviewer.schemas.run import ResponseSnapshot


ROOT = Path(__file__).resolve().parents[1]


class FakeClient:
    timeout = 30.0

    def __init__(self, responses: list[str] | None = None):
        self.responses = list(responses or [])
        self.calls = 0

    def version(self) -> str:
        return "0.11.0-test"

    def inspect_model(self, model: str) -> OllamaModel:
        return OllamaModel(
            name=model,
            digest=f"digest-{model}",
            size=100,
            modified_at="2026-08-30T12:00:00Z",
            family="test",
            parameter_size="1B",
            quantization_level="Q4",
            context_length=16_384,
        )

    def chat_json(self, *_args, **_kwargs) -> OllamaResponse:
        self.calls += 1
        model = _args[0]
        content = (
            self.responses.pop(0)
            if self.responses
            else json.dumps(
                {
                    "schema_version": "review-prediction-v1.0.0",
                    "issues": [],
                    "quality_findings": [],
                }
            )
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


def smoke_config(tmp_path: Path, *, warmups: int = 0) -> Path:
    config = yaml.safe_load(
        (ROOT / "experiments" / "configs" / "smoke.yaml").read_text(
            encoding="utf-8"
        )
    )
    config["output_dir"] = str(tmp_path / "run")
    config["model_slots"] = {
        "model_1": "fake-one:latest",
        "model_2": "fake-two:latest",
        "model_3": "fake-three:latest",
    }
    config["execution"]["warmup_runs"] = warmups
    config["execution"]["checkpoint_every"] = 2
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(config), encoding="utf-8")
    return path


def test_offline_dry_run_never_calls_ollama_and_is_deterministic(tmp_path: Path):
    config = smoke_config(tmp_path)

    class BombClient:
        def __getattribute__(self, name):
            if name.startswith("__"):
                return object.__getattribute__(self, name)
            raise AssertionError(f"Ollama was accessed through {name}")

    first = run_experiment(config, dry_run=True, client=BombClient())
    second = run_experiment(config, dry_run=True, client=BombClient())
    assert first.preflight.schedule_sha256 == second.preflight.schedule_sha256
    assert len(first.preflight.schedule) == 9

    measured = first.preflight.schedule
    chunks = [measured[index : index + 3] for index in range(0, 9, 3)]
    positions: dict[str, set[int]] = {}
    for chunk in chunks:
        assert len({task.sample_id for task in chunk}) == 1
        for position, task in enumerate(chunk):
            positions.setdefault(task.variant, set()).add(position)
    assert all(value == {0, 1, 2} for value in positions.values())

    raw = yaml.safe_load(config.read_text(encoding="utf-8"))
    raw["execution"]["repetitions"] = 3
    config.write_text(yaml.safe_dump(raw), encoding="utf-8")
    repeated = preflight_experiment(config, online=False)
    order_by_sample_and_repetition: dict[tuple[str, int], list[str]] = {}
    for task in repeated.schedule:
        order_by_sample_and_repetition.setdefault(
            (task.sample_id, task.repetition), []
        ).append(task.variant)
    for sample_id in {task.sample_id for task in repeated.schedule}:
        orders = {
            tuple(order_by_sample_and_repetition[(sample_id, repetition)])
            for repetition in (1, 2, 3)
        }
        assert len(orders) == 3

    raw["execution"]["order"] = "randomized"
    config.write_text(yaml.safe_dump(raw), encoding="utf-8")
    randomized_first = preflight_experiment(config, online=False)
    randomized_second = preflight_experiment(config, online=False)
    assert randomized_first.schedule_sha256 == randomized_second.schedule_sha256
    raw["execution"]["order_seed"] += 1
    config.write_text(yaml.safe_dump(raw), encoding="utf-8")
    different_seed = preflight_experiment(config, online=False)
    assert randomized_first.schedule_sha256 != different_seed.schedule_sha256


def test_run_prepared_review_still_rejects_excluded_input():
    prepared = prepare_review(
        "value = 1\n",
        preprocess="raw",
        prompt="zero_shot",
    )
    excluded = replace(
        prepared,
        excluded=True,
        exclusion_reason="coarse fail-safe exclusion",
    )

    class BombClient:
        def chat_json(self, *_args, **_kwargs):
            raise AssertionError("excluded input reached Ollama")

    with pytest.raises(ValueError, match="must not be sent"):
        run_prepared_review(
            excluded,
            model="fake:latest",
            decoding=DecodingSettings(),
            timeout_s=10,
            transport_retries=0,
            retry_backoff_s=0,
            client=BombClient(),
        )


def test_invalid_json_fails_closed_and_retry_preserves_attempt(tmp_path: Path):
    config = smoke_config(tmp_path)
    invalid_client = FakeClient(["not-json"])
    with pytest.raises(ExperimentRunError, match="JSONDecodeError"):
        run_experiment(
            config,
            client=invalid_client,
            allow_dirty=True,
        )

    run_dir = tmp_path / "run"
    records = list((run_dir / "records").glob("*.json"))
    assert len(records) == 1
    failed = json.loads(records[0].read_text(encoding="utf-8"))
    assert failed["status"] == "failed"
    assert failed["response"]["raw_response"] == "not-json"
    assert failed["evaluation"] is None

    with pytest.raises(ExperimentRunError, match="--retry-failed"):
        run_experiment(
            config,
            client=FakeClient(),
            allow_dirty=True,
            resume=True,
        )

    store = RunArtifactStore(run_dir)
    manifest = store.load_manifest()
    failed_record = store.load_record(manifest.schedule[0].task_id)
    assert failed_record is not None
    store.archive_failed_record(failed_record)
    with pytest.raises(ExperimentRunError, match="archived failed attempt"):
        run_experiment(
            config,
            client=FakeClient(),
            allow_dirty=True,
            resume=True,
        )

    valid_client = FakeClient()
    outcome = run_experiment(
        config,
        client=valid_client,
        allow_dirty=True,
        resume=True,
        retry_failed=True,
    )
    assert outcome.summary is not None and outcome.summary.final_metrics_ready
    archived = list((run_dir / "failed_attempts").glob("*.json"))
    assert len(archived) == 1
    assert json.loads(archived[0].read_text())["response"]["raw_response"] == "not-json"
    retried_task = run_dir / "records" / archived[0].name.split(".attempt-")[0]
    retried_record = json.loads(
        (retried_task.with_suffix(".json")).read_text(encoding="utf-8")
    )
    assert retried_record["attempt_index"] == 2
    analysis = analyze_run(run_dir, resamples=1_000)
    retried_variant = next(
        summary
        for summary in analysis["variant_summaries"]
        if summary["failed_attempt_count"] == 1
    )
    assert retried_variant["attempt_count"] == 4
    assert retried_variant["json_validity_rate"] == 0.75
    assert retried_variant["schema_validity_rate"] == 0.75
    assert retried_variant["mean_prompt_tokens"] == 10
    assert retried_variant["mean_completion_tokens"] == 5
    assert retried_variant["mean_latency_s"] == pytest.approx(0.1)


def test_response_snapshot_preserves_exact_unicode_whitespace_and_hash():
    payload = {
        "schema_version": "review-prediction-v1.0.0",
        "issues": [],
        "quality_findings": [
            {
                "finding_type": "dead_code",
                "line_start": 1,
                "line_end": 1,
                "description": "Živopisna suvišna naredba",
                "evidence": "Vrednost se ne koristi\\nni u jednoj grani.",
                "suggestion": "Ukloniti suvišnu naredbu.",
            }
        ],
    }
    raw = "\n\t" + json.dumps(payload, ensure_ascii=False) + "\r\n "
    run = run_prepared_review(
        prepare_review(
            "value = 1\n",
            preprocess="raw",
            prompt="zero_shot",
        ),
        model="fake-one:latest",
        decoding=DecodingSettings(),
        timeout_s=10,
        transport_retries=0,
        retry_backoff_s=0,
        client=FakeClient([raw]),
    )
    assert run.is_valid

    snapshot = _response_snapshot(run)
    expected_hash = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    assert snapshot.raw_response == raw
    assert snapshot.raw_response_sha256 == expected_hash

    round_trip = ResponseSnapshot.model_validate_json(snapshot.model_dump_json())
    assert round_trip.raw_response == raw
    assert round_trip.raw_response_sha256 == expected_hash

    unicode_boundary = "\u2003raw Unicode whitespace\u2002"
    unicode_snapshot = snapshot.model_copy(
        update={
            "raw_response": unicode_boundary,
            "raw_response_sha256": hashlib.sha256(
                unicode_boundary.encode("utf-8")
            ).hexdigest(),
            "prediction": None,
            "json_valid": False,
            "schema_valid": False,
            "error_type": "JSONDecodeError",
            "error_message": "invalid JSON",
        }
    )
    unicode_round_trip = ResponseSnapshot.model_validate(
        unicode_snapshot.model_dump(mode="json")
    )
    assert unicode_round_trip.raw_response == unicode_boundary

    corrupted = snapshot.model_dump(mode="json")
    corrupted["raw_response_sha256"] = "0" * 64
    with pytest.raises(ValidationError, match="raw response hash"):
        ResponseSnapshot.model_validate(corrupted)


def test_frozen_policy_continues_after_expected_task_failure_without_retry(
    tmp_path: Path,
):
    config = yaml.safe_load(
        (ROOT / "experiments" / "configs" / "smoke.yaml").read_text(
            encoding="utf-8"
        )
    )
    config["output_dir"] = str(tmp_path / "run")
    config["model_slots"] = {
        "model_1": "fake-one:latest",
        "model_2": "fake-two:latest",
        "model_3": "fake-three:latest",
    }
    config["execution"]["warmup_runs"] = 0
    config["execution"]["continue_after_task_failure"] = True
    config_path = tmp_path / "continue.yaml"
    config_path.write_text(yaml.safe_dump(config), encoding="utf-8")

    invalid_raw = "\u2003\nž-not-json\\nescaped\t "
    client = FakeClient([invalid_raw])
    outcome = run_experiment(
        config_path,
        client=client,
        allow_dirty=True,
    )
    assert outcome.summary is not None
    assert outcome.summary.failed_tasks == 1
    assert outcome.summary.completed_measured_tasks == 8
    assert not outcome.summary.final_metrics_ready
    assert client.calls == 9

    records = [
        json.loads(path.read_text(encoding="utf-8"))
        for path in sorted((tmp_path / "run" / "records").glob("*.json"))
    ]
    assert len(records) == 9
    assert sum(record["status"] == "failed" for record in records) == 1
    failed = next(record for record in records if record["status"] == "failed")
    assert failed["failure_type"] == "JSONDecodeError"
    assert failed["attempt_index"] == 1
    assert failed["response"]["raw_response"] == invalid_raw
    assert failed["response"]["raw_response_sha256"] == hashlib.sha256(
        invalid_raw.encode("utf-8")
    ).hexdigest()

    resumed_client = FakeClient()
    resumed = run_experiment(
        config_path,
        client=resumed_client,
        allow_dirty=True,
        resume=True,
    )
    assert resumed.summary is not None
    assert resumed.summary.failed_tasks == 1
    assert resumed_client.calls == 0
    assert not (tmp_path / "run" / "failed_attempts").exists()


def test_frozen_policy_aborts_on_runtime_invariant_failure(tmp_path: Path):
    config = yaml.safe_load(
        (ROOT / "experiments" / "configs" / "smoke.yaml").read_text(
            encoding="utf-8"
        )
    )
    config["output_dir"] = str(tmp_path / "run")
    config["model_slots"] = {
        "model_1": "fake-one:latest",
        "model_2": "fake-two:latest",
        "model_3": "fake-three:latest",
    }
    config["execution"]["warmup_runs"] = 0
    config["execution"]["continue_after_task_failure"] = True
    config_path = tmp_path / "abort-invariant.yaml"
    config_path.write_text(yaml.safe_dump(config), encoding="utf-8")

    class WrongDigestClient(FakeClient):
        def chat_json(self, *args, **kwargs) -> OllamaResponse:
            response = super().chat_json(*args, **kwargs)
            assert response.placement is not None
            return replace(
                response,
                placement=replace(response.placement, digest="unexpected-digest"),
            )

    client = WrongDigestClient()
    with pytest.raises(ExperimentRunError, match="RuntimeModelDigestMismatchError"):
        run_experiment(
            config_path,
            client=client,
            allow_dirty=True,
        )
    assert client.calls == 1
    record = next((tmp_path / "run" / "records").glob("*.json"))
    persisted = json.loads(record.read_text(encoding="utf-8"))
    assert persisted["status"] == "failed"
    assert persisted["failure_type"] == "RuntimeModelDigestMismatchError"


@pytest.mark.parametrize(
    ("failure_kind", "expected_type"),
    (
        ("schema", "PredictionSchemaError"),
        ("transport", "OllamaTransportError"),
    ),
)
def test_frozen_policy_continues_schema_and_transport_failures_without_retry(
    tmp_path: Path,
    failure_kind: str,
    expected_type: str,
):
    config = yaml.safe_load(
        (ROOT / "experiments" / "configs" / "smoke.yaml").read_text(
            encoding="utf-8"
        )
    )
    config["output_dir"] = str(tmp_path / "run")
    config["model_slots"] = {
        "model_1": "fake-one:latest",
        "model_2": "fake-two:latest",
        "model_3": "fake-three:latest",
    }
    config["execution"]["warmup_runs"] = 0
    config["execution"]["continue_after_task_failure"] = True
    config_path = tmp_path / f"{failure_kind}.yaml"
    config_path.write_text(yaml.safe_dump(config), encoding="utf-8")

    if failure_kind == "schema":
        client = FakeClient(["{}"])
    else:
        class OneTransportFailureClient(FakeClient):
            def chat_json(self, *args, **kwargs) -> OllamaResponse:
                if self.calls == 0:
                    self.calls += 1
                    raise OllamaTransportError(
                        "bounded transport attempts exhausted",
                        attempts=3,
                    )
                return super().chat_json(*args, **kwargs)

        client = OneTransportFailureClient()

    outcome = run_experiment(
        config_path,
        client=client,
        allow_dirty=True,
    )
    assert outcome.summary is not None
    assert outcome.summary.failed_tasks == 1
    assert outcome.summary.completed_measured_tasks == 8
    assert not outcome.summary.final_metrics_ready
    assert client.calls == 9
    failed = next(
        json.loads(path.read_text(encoding="utf-8"))
        for path in (tmp_path / "run" / "records").glob("*.json")
        if json.loads(path.read_text(encoding="utf-8"))["status"] == "failed"
    )
    assert failed["failure_type"] == expected_type
    assert not (tmp_path / "run" / "failed_attempts").exists()


def test_prediction_outside_source_coordinates_is_invalid():
    prepared = prepare_review(
        "print('x')\n",
        preprocess="raw",
        prompt="zero_shot",
    )
    invalid = json.dumps(
        {
            "schema_version": "review-prediction-v1.0.0",
            "issues": [
                {
                    "issue_type": "runtime",
                    "severity": "high",
                    "line_start": 9,
                    "line_end": 9,
                    "description": "Location is outside the supplied source.",
                    "evidence": "The reported line does not exist in this one-line program.",
                    "trigger": None,
                    "suggestion": "Report an original source coordinate.",
                }
            ],
            "quality_findings": [],
        }
    )
    run = run_prepared_review(
        prepared,
        model="fake:latest",
        decoding=DecodingSettings(),
        timeout_s=10,
        transport_retries=0,
        retry_backoff_s=0,
        client=FakeClient([invalid]),
    )
    assert run.json_valid
    assert run.schema_valid
    assert not run.is_valid
    assert run.error_type == "SourceCoordinateError"


def test_scored_review_requires_runtime_placement_verification():
    class MissingPlacementClient(FakeClient):
        def chat_json(self, *args, **kwargs) -> OllamaResponse:
            return replace(
                super().chat_json(*args, **kwargs),
                placement=None,
                placement_error="OllamaProtocolError: /api/ps unavailable",
            )

    prepared = prepare_review(
        "print('x')\n",
        preprocess="raw",
        prompt="zero_shot",
    )
    run = run_prepared_review(
        prepared,
        model="fake-one:latest",
        decoding=DecodingSettings(),
        timeout_s=10,
        transport_retries=0,
        retry_backoff_s=0,
        client=MissingPlacementClient(),
        expected_model_digest="digest-fake-one:latest",
        require_runtime_placement=True,
    )
    assert run.schema_valid
    assert not run.is_valid
    assert run.error_type == "RuntimePlacementUnavailableError"


def test_static_analysis_failure_is_not_rendered_as_success(monkeypatch):
    class Result:
        stdout = "not-json"
        stderr = "fatal analyzer output"
        returncode = 1

    monkeypatch.setattr(
        "src.reviewer.preprocessing.static_analysis.subprocess.run",
        lambda *_args, **_kwargs: Result(),
    )
    with pytest.raises(StaticAnalysisError, match="non-JSON"):
        preprocess_static_analysis("value = 1\n")


def test_static_analysis_rejects_fatal_pylint_diagnostics(monkeypatch):
    class Result:
        stdout = "[]"
        stderr = ""
        returncode = 1

    monkeypatch.setattr(
        "src.reviewer.preprocessing.static_analysis.subprocess.run",
        lambda *_args, **_kwargs: Result(),
    )
    with pytest.raises(StaticAnalysisError, match="fatal"):
        preprocess_static_analysis("value = 1\n")


def test_static_analysis_never_injects_rcfile_diagnostics():
    rendered = preprocess_static_analysis("def add(a, b):\n    return a + b\n")
    assert "unrecognized-option" not in rendered
    assert "pylint-static.ini" not in rendered


def test_static_analysis_normalizes_temporary_module_names(monkeypatch):
    class Result:
        stderr = ""
        returncode = 4

        def __init__(self, temporary_path: str):
            stem = Path(temporary_path).stem
            self.stdout = json.dumps(
                [
                    {
                        "absolutePath": temporary_path,
                        "line": 1,
                        "column": 0,
                        "symbol": "import-self",
                        "message-id": "W0406",
                        "message": f"Module {stem} imports {stem}",
                    }
                ]
            )

    monkeypatch.setattr(
        "src.reviewer.preprocessing.static_analysis.subprocess.run",
        lambda command, **_kwargs: Result(command[-1]),
    )
    first = preprocess_static_analysis("value = 1\n")
    second = preprocess_static_analysis("value = 1\n")
    assert first == second
    assert "review_input" in first


def test_atomic_write_has_a_windows_compatible_permission_fallback(
    tmp_path: Path,
    monkeypatch,
):
    monkeypatch.delattr("src.reviewer.artifacts.os.fchmod")
    output = tmp_path / "artifact.txt"
    atomic_write_text(output, "durable\n")
    assert output.read_text(encoding="utf-8") == "durable\n"
    immutable = tmp_path / "manifest.json"
    atomic_write_text(immutable, "{}\n", exclusive=True, mode=0o444)
    assert immutable.read_text(encoding="utf-8") == "{}\n"


def test_online_preflight_requires_resolved_model_slots():
    with pytest.raises(ValueError, match="OLLAMA_MODEL_1"):
        preflight_experiment(
            ROOT / "experiments" / "configs" / "smoke.yaml",
            online=True,
            client=FakeClient(),
            allow_dirty=True,
            environ={},
        )


def test_hardware_selection_is_one_deterministic_sample_per_length_band():
    source_samples = load_samples(
        ROOT / "examples" / "python-samples",
        ROOT / "examples" / "reference-annotations",
    )
    bands = [
        (LengthBand.SHORT, 10),
        (LengthBand.MEDIUM, 101),
        (LengthBand.LONG, 401),
    ]
    samples = [
        Sample(
            sample_id=sample.sample_id,
            source=sample.source,
            code=sample.code,
            reference=sample.reference.model_copy(
                update={
                    "eligibility": sample.reference.eligibility.model_copy(
                        update={"length_band": band, "lines_of_code": lines}
                    )
                }
            ),
        )
        for sample, (band, lines) in zip(source_samples, bands)
    ]
    config = load_experiment_config(
        ROOT / "experiments" / "configs" / "hardware_benchmark.yaml"
    )
    first = _selected_samples(config, samples)
    second = _selected_samples(config, samples)
    assert [sample.sample_id for sample in first] == [
        sample.sample_id for sample in second
    ]
    assert {
        sample.reference.eligibility.length_band.value for sample in first
    } == {"short", "medium", "long"}


def test_hardware_benchmark_uses_unscored_calibration_records(tmp_path: Path):
    records = []
    for band, line_count in (("short", 10), ("medium", 101), ("long", 401)):
        code = "".join(f"value_{index} = {index}\n" for index in range(line_count))
        records.append(
            {
                "sample_id": f"calibration-{band}",
                "dataset_version": "0.2.0",
                "language": "python",
                "code": code,
                "code_sha256": hashlib.sha256(code.encode("utf-8")).hexdigest(),
                "provenance": {},
                "metadata": {"syntax_valid": True, "length_band": band},
                "annotation": {"status": "unlabeled", "ground_truth": None},
            }
        )
    samples_path = tmp_path / "calibration.jsonl"
    samples_path.write_text(
        "".join(json.dumps(record) + "\n" for record in records),
        encoding="utf-8",
    )
    raw = yaml.safe_load(
        (ROOT / "experiments/configs/hardware_benchmark.yaml").read_text(
            encoding="utf-8"
        )
    )
    raw["samples_path"] = str(samples_path)
    raw["expected_sample_count"] = 3
    raw["output_dir"] = str(tmp_path / "run")
    raw["model_slots"] = {
        "model_1": "fake-one:latest",
        "model_2": "fake-two:latest",
        "model_3": "fake-three:latest",
    }
    config_path = tmp_path / "hardware.yaml"
    config_path.write_text(yaml.safe_dump(raw), encoding="utf-8")

    outcome = run_experiment(
        config_path,
        client=FakeClient(),
        allow_dirty=True,
    )
    assert outcome.summary is not None
    assert outcome.summary.diagnostic_tasks == 9
    assert not outcome.summary.final_metrics_ready
    records = [
        json.loads(line)
        for line in (tmp_path / "run/records.jsonl").read_text().splitlines()
    ]
    diagnostics = [record for record in records if record["status"] == "diagnostic"]
    assert len(diagnostics) == 9
    assert all(record["evaluation"] is None for record in diagnostics)


def test_hardware_smoke_records_expected_long_context_capacity(
    tmp_path: Path,
):
    records = []
    for band, line_count in (("short", 10), ("medium", 101), ("long", 401)):
        code = "".join(f"value_{index} = {index}\n" for index in range(line_count))
        records.append(
            {
                "sample_id": f"calibration-{band}",
                "dataset_version": "0.2.0",
                "language": "python",
                "code": code,
                "code_sha256": hashlib.sha256(code.encode("utf-8")).hexdigest(),
                "provenance": {},
                "metadata": {"syntax_valid": True, "length_band": band},
                "annotation": {"status": "unlabeled", "ground_truth": None},
            }
        )
    samples_path = tmp_path / "calibration.jsonl"
    samples_path.write_text(
        "".join(json.dumps(record) + "\n" for record in records),
        encoding="utf-8",
    )
    raw = yaml.safe_load(
        (ROOT / "experiments/configs/hardware_benchmark.yaml").read_text(
            encoding="utf-8"
        )
    )
    raw["samples_path"] = str(samples_path)
    raw["expected_sample_count"] = 3
    raw["output_dir"] = str(tmp_path / "run")
    raw["model_slots"] = {
        "model_1": "fake-one:latest",
        "model_2": "fake-two:latest",
        "model_3": "fake-three:latest",
    }
    config_path = tmp_path / "hardware.yaml"
    config_path.write_text(yaml.safe_dump(raw), encoding="utf-8")

    class LongOverflowClient(FakeClient):
        def chat_json(self, *args, **kwargs) -> OllamaResponse:
            user = args[2]
            if "value_400 = 400" in user:
                self.calls += 1
                raise OllamaContextOverflowError(
                    prompt_tokens=7_220,
                    context_length=8_192,
                    attempts=1,
                )
            return super().chat_json(*args, **kwargs)

    outcome = run_experiment(
        config_path,
        client=LongOverflowClient(),
        allow_dirty=True,
    )
    assert outcome.summary is not None
    assert outcome.summary.failed_tasks == 0
    assert outcome.summary.diagnostic_tasks == 6
    assert outcome.summary.capacity_overflow_tasks == 3
    store = RunArtifactStore(tmp_path / "run")
    manifest = store.load_manifest()
    persisted = store.ordered_records(manifest)
    findings = validate_hardware_smoke_run(manifest, persisted)
    assert len(findings) == 3
    assert {finding["model_slot"] for finding in findings} == {
        "model_1",
        "model_2",
        "model_3",
    }
    assert all(finding["length_band"] == "long" for finding in findings)
    assert all(finding["prompt_tokens"] == 7_220 for finding in findings)
    assert all(finding["effective_limit"] == 8_192 for finding in findings)
    assert all(
        finding["limit_source"] == "ollama_context"
        for finding in findings
    )


def test_hardware_smoke_records_soft_input_budget_capacity(
    tmp_path: Path,
):
    records = []
    for band, line_count in (("short", 10), ("medium", 101), ("long", 401)):
        code = "".join(f"value_{index} = {index}\n" for index in range(line_count))
        records.append(
            {
                "sample_id": f"calibration-{band}",
                "dataset_version": "0.2.0",
                "language": "python",
                "code": code,
                "code_sha256": hashlib.sha256(code.encode("utf-8")).hexdigest(),
                "provenance": {},
                "metadata": {"syntax_valid": True, "length_band": band},
                "annotation": {"status": "unlabeled", "ground_truth": None},
            }
        )
    samples_path = tmp_path / "calibration.jsonl"
    samples_path.write_text(
        "".join(json.dumps(record) + "\n" for record in records),
        encoding="utf-8",
    )
    raw = yaml.safe_load(
        (ROOT / "experiments/configs/hardware_benchmark.yaml").read_text(
            encoding="utf-8"
        )
    )
    raw["samples_path"] = str(samples_path)
    raw["expected_sample_count"] = 3
    raw["output_dir"] = str(tmp_path / "run")
    raw["model_slots"] = {
        "model_1": "fake-one:latest",
        "model_2": "fake-two:latest",
        "model_3": "fake-three:latest",
    }
    config_path = tmp_path / "hardware.yaml"
    config_path.write_text(yaml.safe_dump(raw), encoding="utf-8")

    class SoftBudgetClient(FakeClient):
        def chat_json(self, *args, **kwargs) -> OllamaResponse:
            response = super().chat_json(*args, **kwargs)
            if args[0] == "fake-one:latest" and "value_400 = 400" in args[2]:
                return replace(response, prompt_eval_count=7_046)
            if (
                args[0] == "fake-three:latest"
                and "value_9 = 9" in args[2]
                and "value_10 = 10" not in args[2]
            ):
                return replace(response, content="{not-json")
            return response

    outcome = run_experiment(
        config_path,
        client=SoftBudgetClient(),
        allow_dirty=True,
    )
    assert outcome.summary is not None
    assert outcome.summary.failed_tasks == 0
    assert outcome.summary.diagnostic_tasks == 7
    assert outcome.summary.diagnostic_failure_tasks == 1
    assert outcome.summary.capacity_overflow_tasks == 1
    store = RunArtifactStore(tmp_path / "run")
    manifest = store.load_manifest()
    findings = validate_hardware_smoke_run(
        manifest,
        store.ordered_records(manifest),
    )
    assert [
        finding
        for finding in findings
        if finding["finding_type"] == "capacity_overflow"
    ] == [
        {
            "finding_type": "capacity_overflow",
            "model_slot": "model_1",
            "sample_id": "calibration-long",
            "length_band": "long",
            "prompt_tokens": 7_046,
            "effective_limit": 6_656,
            "limit_source": "fixed_input_budget",
        }
    ]
    assert [
        finding
        for finding in findings
        if finding["finding_type"] == "diagnostic_failure"
    ] == [
        {
            "finding_type": "diagnostic_failure",
            "model_slot": "model_3",
            "sample_id": "calibration-short",
            "length_band": "short",
            "failure_type": "JSONDecodeError",
            "prompt_tokens": 10,
            "completion_tokens": 5,
            "latency_s": 0.1,
        }
    ]


def test_soft_input_budget_overflow_remains_fatal_for_scored_work():
    class SoftBudgetClient(FakeClient):
        def chat_json(self, *args, **kwargs) -> OllamaResponse:
            return replace(
                super().chat_json(*args, **kwargs),
                prompt_eval_count=7_046,
            )

    run = run_prepared_review(
        prepare_review(
            "value = 1\n",
            preprocess="raw",
            prompt="zero_shot",
        ),
        model="fake-one:latest",
        decoding=DecodingSettings(num_ctx=8_192, num_predict=1_536),
        timeout_s=30,
        transport_retries=0,
        retry_backoff_s=0,
        client=SoftBudgetClient(),
    )
    assert run.error_type == "ContextBudgetError"
    assert run.capacity_prompt_tokens == 7_046
    assert run.capacity_effective_limit == 6_656
    assert run.capacity_limit_source == "fixed_input_budget"
    assert "ContextBudgetError" not in CONTINUABLE_TASK_FAILURES


def test_public_smoke_keeps_output_failures_strict(tmp_path: Path):
    config = smoke_config(tmp_path)
    with pytest.raises(ExperimentRunError, match="JSONDecodeError"):
        run_experiment(
            config,
            client=FakeClient(responses=["{not-json"]),
            allow_dirty=True,
        )
    record_path = next((tmp_path / "run/records").glob("*.json"))
    record = json.loads(record_path.read_text(encoding="utf-8"))
    assert record["status"] == "failed"
    assert record["failure_type"] == "JSONDecodeError"


def test_diagnostic_output_failure_guard_rejects_scored_transport_and_placement():
    config = SimpleNamespace(
        allow_diagnostic_output_failures=True,
        decoding=SimpleNamespace(num_ctx=8_192),
    )
    task = SimpleNamespace(kind="measured", score_prediction=False)
    run = SimpleNamespace(
        error_type="JSONDecodeError",
        runtime_processor="gpu",
        runtime_context_length=8_192,
        runtime_model_digest="digest",
        placement_error=None,
    )
    assert _is_diagnostic_output_failure(
        config,
        task,
        run,
        expected_model_digest="digest",
    )
    for changed_task, changed_run, allowed in (
        (SimpleNamespace(kind="measured", score_prediction=True), run, True),
        (task, SimpleNamespace(**{**vars(run), "error_type": "OllamaTransportError"}), True),
        (task, SimpleNamespace(**{**vars(run), "runtime_processor": None}), True),
        (task, SimpleNamespace(**{**vars(run), "runtime_processor": "partial_gpu_cpu"}), True),
        (task, SimpleNamespace(**{**vars(run), "runtime_model_digest": "wrong"}), True),
        (task, run, False),
    ):
        candidate_config = SimpleNamespace(
            allow_diagnostic_output_failures=allowed,
            decoding=config.decoding,
        )
        assert not _is_diagnostic_output_failure(
            candidate_config,
            changed_task,
            changed_run,
            expected_model_digest="digest",
        )


def test_hardware_smoke_allows_long_exclusion_but_checks_warmup_gpu():
    manifest = SimpleNamespace(
        dataset=SimpleNamespace(
            samples=[
                SimpleNamespace(
                    sample_id=f"calibration-{band}",
                    length_band=band,
                    selected=True,
                )
                for band in ("short", "medium", "long")
            ]
        ),
        config={"diagnostic_context_overflow_bands": ["long"]},
    )
    records = []
    for slot in ("model_1", "model_2", "model_3"):
        records.append(
            SimpleNamespace(
                task=SimpleNamespace(kind="warmup", model_slot=slot),
                status="warmup",
                response=SimpleNamespace(runtime_processor="gpu"),
            )
        )
        for band in ("short", "medium"):
            records.append(
                SimpleNamespace(
                    task=SimpleNamespace(
                        kind="measured",
                        model_slot=slot,
                        sample_id=f"calibration-{band}",
                    ),
                    status="diagnostic",
                    response=SimpleNamespace(runtime_processor="gpu"),
                )
            )
        records.append(
            SimpleNamespace(
                task=SimpleNamespace(
                    kind="measured",
                    model_slot=slot,
                    sample_id="calibration-long",
                ),
                status="excluded",
                response=None,
            )
        )
    assert validate_hardware_smoke_run(manifest, records) == []

    records[0].response.runtime_processor = "partial_gpu_cpu"
    with pytest.raises(ValueError, match="warmups require"):
        validate_hardware_smoke_run(manifest, records)


def test_hardware_smoke_rejects_unexpected_short_context_overflow(
    tmp_path: Path,
):
    records = []
    for band, line_count in (("short", 10), ("medium", 101), ("long", 401)):
        code = "".join(f"value_{index} = {index}\n" for index in range(line_count))
        records.append(
            {
                "sample_id": f"calibration-{band}",
                "dataset_version": "0.2.0",
                "language": "python",
                "code": code,
                "code_sha256": hashlib.sha256(code.encode("utf-8")).hexdigest(),
                "provenance": {},
                "metadata": {"syntax_valid": True, "length_band": band},
                "annotation": {"status": "unlabeled", "ground_truth": None},
            }
        )
    samples_path = tmp_path / "calibration.jsonl"
    samples_path.write_text(
        "".join(json.dumps(record) + "\n" for record in records),
        encoding="utf-8",
    )
    raw = yaml.safe_load(
        (ROOT / "experiments/configs/hardware_benchmark.yaml").read_text(
            encoding="utf-8"
        )
    )
    raw["samples_path"] = str(samples_path)
    raw["expected_sample_count"] = 3
    raw["output_dir"] = str(tmp_path / "run")
    raw["model_slots"] = {
        "model_1": "fake-one:latest",
        "model_2": "fake-two:latest",
        "model_3": "fake-three:latest",
    }
    config = tmp_path / "hardware.yaml"
    config.write_text(yaml.safe_dump(raw), encoding="utf-8")

    class AlwaysOverflowClient(FakeClient):
        def chat_json(self, *args, **kwargs) -> OllamaResponse:
            raise OllamaContextOverflowError(
                prompt_tokens=7_000,
                context_length=8_192,
                attempts=1,
            )

    with pytest.raises(ExperimentRunError, match="OllamaContextOverflowError"):
        run_experiment(
            config,
            client=AlwaysOverflowClient(),
            allow_dirty=True,
        )


def test_recorded_match_adjudications_finalize_ambiguous_metrics(tmp_path: Path):
    samples = tmp_path / "samples"
    references = tmp_path / "references"
    samples.mkdir()
    references.mkdir()
    for name in ("binary_search_buggy", "list_dedup_clean"):
        (samples / f"{name}.py").write_text(
            (
                ROOT / "examples" / "python-samples" / f"{name}.py"
            ).read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        (references / f"{name}.json").write_text(
            (
                ROOT / "examples" / "reference-annotations" / f"{name}.json"
            ).read_text(encoding="utf-8"),
            encoding="utf-8",
        )

    config = yaml.safe_load(
        (ROOT / "experiments" / "configs" / "smoke.yaml").read_text(
            encoding="utf-8"
        )
    )
    config.update(
        {
            "samples_path": str(samples),
            "references_path": str(references),
            "expected_sample_count": 2,
            "output_dir": str(tmp_path / "run"),
            "model_slots": {
                "model_1": "fake-one:latest",
                "model_2": "fake-two:latest",
                "model_3": "fake-three:latest",
            },
            "variants": [
                {
                    "name": "ambiguous",
                    "model_slot": "model_1",
                    "preprocess": "raw",
                    "prompt": "zero_shot",
                }
            ],
        }
    )
    config["execution"]["warmup_runs"] = 0
    config_path = tmp_path / "ambiguous.yaml"
    config_path.write_text(yaml.safe_dump(config), encoding="utf-8")

    class AmbiguousClient(FakeClient):
        def chat_json(self, _model, _system, user, **_kwargs) -> OllamaResponse:
            self.calls += 1
            issues = []
            if "def binary_search" in user:
                issues.append(
                    {
                        "issue_type": "runtime",
                        "severity": "high",
                        "line_start": 4,
                        "line_end": 4,
                        "description": "The binary-search upper bound can be invalid.",
                        "evidence": "The search can later index one position beyond the list.",
                        "trigger": "The target is greater than all list elements.",
                        "suggestion": "Use the final valid list index as the upper bound.",
                    }
                )
            return OllamaResponse(
                content=json.dumps(
                    {
                        "schema_version": "review-prediction-v1.0.0",
                        "issues": issues,
                        "quality_findings": [],
                    }
                ),
                prompt_eval_count=10,
                eval_count=5,
                total_duration_s=0.1,
                eval_duration_s=0.1,
                load_duration_s=0.01,
                prompt_eval_duration_s=0.02,
                done_reason="stop",
                attempts=1,
                placement=OllamaPlacement(
                    model=_model,
                    digest=f"digest-{_model}",
                    size_bytes=100,
                    size_vram_bytes=100,
                    context_length=8192,
                ),
            )

    outcome = run_experiment(
        config_path,
        client=AmbiguousClient(),
        allow_dirty=True,
    )
    assert outcome.summary is not None
    assert outcome.summary.unresolved_candidate_pairs == 2
    with pytest.raises(ValueError, match="ambiguous"):
        analyze_run(tmp_path / "run", resamples=1_000)

    record = next(
        json.loads(path.read_text(encoding="utf-8"))
        for path in (tmp_path / "run" / "records").glob("*.json")
        if json.loads(path.read_text(encoding="utf-8"))["task"]["sample_id"]
        == "binary_search_buggy"
    )
    pairs = record["evaluation"]["ambiguous_candidate_pairs"]
    decisions = [
        {
            "schema_version": "match-adjudication-v1.0.0",
            "manifest_id": outcome.manifest.manifest_id,
            "task_id": record["task"]["task_id"],
            "prediction_id": pair["prediction_id"],
            "reference_issue_id": pair["reference_issue_id"],
            "same_issue": index == 0,
            "adjudicator": "author",
            "rationale": "The code-grounded descriptions identify the same issue."
            if index == 0
            else "The prediction does not describe this second reference issue.",
            "decided_at": "2026-08-30T15:00:00+02:00",
        }
        for index, pair in enumerate(pairs)
    ]
    adjudications = tmp_path / "adjudications.jsonl"
    adjudications.write_text(
        "".join(json.dumps(decision) + "\n" for decision in decisions),
        encoding="utf-8",
    )
    analysis = analyze_run(
        tmp_path / "run",
        adjudications_path=adjudications,
        resamples=1_000,
    )
    assert analysis["adjudications"]["decision_count"] == 2
    assert analysis["variant_summaries"][0]["tp"] == 1
