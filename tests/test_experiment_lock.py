from __future__ import annotations

import copy
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from src.reviewer.experiment_lock import (
    _census_preparation_preflights,
    _validate_approved_census_aggregates,
    _validate_effective_census_eligibility,
    create_lock_template,
    load_experiment_lock,
    verify_experiment_lock,
)
from src.reviewer.experiment import CONTINUABLE_TASK_FAILURES
from src.reviewer.schemas.lock import ExperimentLock
from src.reviewer.preflight import preflight_experiment
from src.reviewer.token_census import (
    EXPECTED_ABLATION_CENSUS_AGGREGATE,
    EXPECTED_PRIMARY_CENSUS_AGGREGATE,
)
from src.reviewer.token_census_generation import (
    CENSUS_PREPARATION_RUNTIME_KEYS,
)


ROOT = Path(__file__).resolve().parents[1]
LOCK_PATH = ROOT / "experiments" / "experiment-lock-v1.json"


def test_lock_census_aggregate_preflights_strip_only_runtime_identity(
    monkeypatch: pytest.MonkeyPatch,
):
    observed: list[dict[str, str]] = []

    def fake_preflight(_path, *, online, environ):
        assert online is False
        observed.append(environ)
        return object()

    monkeypatch.setattr(
        "src.reviewer.experiment_lock.preflight_experiment",
        fake_preflight,
    )
    environment = {
        key: f"value-{key}"
        for key in CENSUS_PREPARATION_RUNTIME_KEYS
    }
    environment.update(
        {
            "OLLAMA_MODEL_1": "model-one:tag",
            "OLLAMA_MODEL_2": "model-two:tag",
            "OLLAMA_MODEL_3": "model-three:tag",
            "PROMPT_CONFIG_TEST_INPUT": "retained",
        }
    )
    results = _census_preparation_preflights(environment)
    assert len(results) == 3
    assert len(observed) == 3
    assert all(
        not CENSUS_PREPARATION_RUNTIME_KEYS & value.keys()
        and value["OLLAMA_MODEL_1"] == "model-one:tag"
        and value["PROMPT_CONFIG_TEST_INPUT"] == "retained"
        for value in observed
    )


def test_finalizer_accepts_only_approved_census_aggregates():
    primary = copy.deepcopy(EXPECTED_PRIMARY_CENSUS_AGGREGATE)
    ablation = copy.deepcopy(EXPECTED_ABLATION_CENSUS_AGGREGATE)
    _validate_approved_census_aggregates(primary, ablation)

    primary["eligible"] += 1
    with pytest.raises(ValueError, match="primary aggregate"):
        _validate_approved_census_aggregates(primary, ablation)

    primary = copy.deepcopy(EXPECTED_PRIMARY_CENSUS_AGGREGATE)
    ablation["by_variant"]["model_1_full"]["eligible"] += 1
    with pytest.raises(ValueError, match="ablation aggregate"):
        _validate_approved_census_aggregates(primary, ablation)


def test_finalizer_accepts_only_approved_effective_census_eligibility():
    primary_samples = [
        SimpleNamespace(sample_id=f"primary-{index}")
        for index in range(133)
    ]
    primary_counts = EXPECTED_PRIMARY_CENSUS_AGGREGATE[
        "eligible_by_cell"
    ]
    primary = SimpleNamespace(
        selected_samples=primary_samples,
        config=SimpleNamespace(
            variants=[
                SimpleNamespace(name=name) for name in primary_counts
            ]
        ),
        context_exclusions={
            (name, sample.sample_id): "token exclusion"
            for name, count in primary_counts.items()
            for sample in primary_samples[count:]
        },
    )
    ablation_samples = [
        SimpleNamespace(sample_id=f"ablation-{index}")
        for index in range(67)
    ]
    ablation = SimpleNamespace(
        selected_samples=ablation_samples,
        config=SimpleNamespace(
            variants=[
                SimpleNamespace(name="model_1_full"),
                SimpleNamespace(name="model_1_reduced"),
            ]
        ),
        context_exclusions={
            (name, sample.sample_id): "paired token exclusion"
            for name in ("model_1_full", "model_1_reduced")
            for sample in ablation_samples[11:]
        },
    )
    _validate_effective_census_eligibility(primary, ablation)

    first_exclusion = next(iter(primary.context_exclusions))
    primary.context_exclusions.pop(first_exclusion)
    with pytest.raises(ValueError, match="effective primary"):
        _validate_effective_census_eligibility(primary, ablation)
    primary.context_exclusions[first_exclusion] = "token exclusion"

    first_ablation_exclusion = next(iter(ablation.context_exclusions))
    ablation.context_exclusions.pop(first_ablation_exclusion)
    with pytest.raises(ValueError, match="effective ablation"):
        _validate_effective_census_eligibility(primary, ablation)


def test_committed_lock_template_verifies_static_methodology():
    lock = load_experiment_lock(LOCK_PATH)
    unresolved = verify_experiment_lock(lock, require_frozen=False)
    assert lock.status == "template"
    assert lock.experiment_version == "thesis-experiment-v1.2.0"
    assert set(unresolved) == {
        "lock.environment.runtime",
        "lock.private_artifacts[4].sha256",
        *(
            f"lock.models[{index}].{field}"
            for index in range(3)
            for field in (
                "tag",
                "digest",
                "quantization",
                "advertised_context_length",
            )
        ),
    }
    assert [
        path
        for path in unresolved
        if path.startswith("lock.private_artifacts[")
    ] == ["lock.private_artifacts[4].sha256"]
    assert "lock.methodology.resolved_subsets" not in unresolved
    subsets = lock.methodology["resolved_subsets"]
    assert len(subsets["benchmark_sample_order"]) == 200
    assert len(subsets["calibration_sample_ids"]) == 15
    assert subsets["core_sample_ids"]
    assert subsets["stability_sample_ids"]
    assert subsets["context_reduction_sample_ids"]
    assert subsets["few_shot_exemplars"]["exemplar_count"] == 3
    census_artifact = next(
        artifact
        for artifact in lock.private_artifacts
        if artifact.name == "token_census"
    )
    assert census_artifact.sha256.startswith("UNRESOLVED_")
    assert lock.methodology["token_census"]["input_budget_tokens"] == 6656
    execution = lock.methodology["execution"]
    assert execution["continue_after_task_failure"] is True
    assert set(execution["continuable_failure_types"]) == CONTINUABLE_TASK_FAILURES
    assert {
        "runpod_launcher",
        "runpod_bootstrap",
        "runpod_freeze_recovery",
        "runpod_gpu_attestation",
        "runpod_overnight",
        "runpod_stop_hook",
        "token_census_implementation",
        "token_census_schema",
    } <= {artifact.name for artifact in lock.static_artifacts}
    with pytest.raises(ValueError, match="scored inference requires"):
        verify_experiment_lock(lock, require_frozen=True)


def test_frozen_lock_cannot_retain_any_placeholder():
    data = create_lock_template().model_dump(mode="json")
    data["status"] = "frozen"
    data["frozen_at"] = "2026-08-30T15:00:00+02:00"
    with pytest.raises(ValidationError, match="unresolved"):
        ExperimentLock.model_validate(data)


def test_lock_detects_a_changed_methodology_hash():
    lock = load_experiment_lock(LOCK_PATH)
    data = lock.model_dump(mode="json")
    data["static_artifacts"][0]["sha256"] = "0" * 64
    tampered = ExperimentLock.model_validate(data)
    with pytest.raises(ValueError, match="prediction_schema"):
        verify_experiment_lock(tampered, require_frozen=False)


def test_scored_online_preflight_is_blocked_by_template_lock():
    with pytest.raises(ValueError, match="scored inference requires"):
        preflight_experiment(
            ROOT / "experiments" / "configs" / "primary_matrix.yaml",
            online=True,
            environ={},
        )
