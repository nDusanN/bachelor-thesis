from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from src.reviewer.experiment_lock import (
    create_lock_template,
    load_experiment_lock,
    verify_experiment_lock,
)
from src.reviewer.experiment import CONTINUABLE_TASK_FAILURES
from src.reviewer.schemas.lock import ExperimentLock
from src.reviewer.preflight import preflight_experiment


ROOT = Path(__file__).resolve().parents[1]
LOCK_PATH = ROOT / "experiments" / "experiment-lock-v1.json"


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
