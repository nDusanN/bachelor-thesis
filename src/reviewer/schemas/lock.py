"""Machine-verifiable pre-results experiment freeze contract."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import AwareDatetime, Field, JsonValue, model_validator

from .common import StrictModel


EXPERIMENT_LOCK_SCHEMA_VERSION = "experiment-lock-v1.0.0"
UNRESOLVED_PREFIX = "UNRESOLVED_"


class LockedArtifact(StrictModel):
    name: str = Field(min_length=2)
    path: str = Field(min_length=1)
    sha256: str = Field(
        pattern=r"^(?:[a-f0-9]{64}|UNRESOLVED_[A-Z0-9_]+)$"
    )
    purpose: str = Field(min_length=5)


class LockedModel(StrictModel):
    slot: Literal["model_1", "model_2", "model_3"]
    tag: str = Field(min_length=2)
    digest: str = Field(min_length=8)
    quantization: str = Field(min_length=2)
    advertised_context_length: int | str

    @model_validator(mode="after")
    def validate_context(self) -> "LockedModel":
        if (
            isinstance(self.advertised_context_length, int)
            and self.advertised_context_length < 8192
        ):
            raise ValueError("locked models must support the frozen 8192 context")
        return self


class ExperimentLock(StrictModel):
    schema_version: Literal["experiment-lock-v1.0.0"]
    experiment_version: str = Field(
        pattern=r"^thesis-experiment-v[0-9]+\.[0-9]+\.[0-9]+$"
    )
    status: Literal["template", "frozen"]
    frozen_at: AwareDatetime | None = None
    change_policy: str = Field(min_length=20)
    static_artifacts: list[LockedArtifact] = Field(min_length=1)
    private_artifacts: list[LockedArtifact] = Field(min_length=1)
    models: list[LockedModel] = Field(min_length=3, max_length=3)
    environment: dict[str, JsonValue]
    methodology: dict[str, JsonValue]

    @property
    def unresolved_fields(self) -> tuple[str, ...]:
        unresolved: list[str] = []

        def inspect(value: object, path: str) -> None:
            if isinstance(value, str) and (
                value.startswith(UNRESOLVED_PREFIX)
                or value.startswith("${")
            ):
                unresolved.append(path)
            elif isinstance(value, dict):
                for key, nested in value.items():
                    inspect(nested, f"{path}.{key}")
            elif isinstance(value, list):
                for index, nested in enumerate(value):
                    inspect(nested, f"{path}[{index}]")

        inspect(self.model_dump(mode="json"), "lock")
        return tuple(unresolved)

    @model_validator(mode="after")
    def validate_freeze_state(self) -> "ExperimentLock":
        artifact_names = [
            artifact.name
            for artifact in [*self.static_artifacts, *self.private_artifacts]
        ]
        artifact_paths = [
            artifact.path
            for artifact in [*self.static_artifacts, *self.private_artifacts]
        ]
        if len(artifact_names) != len(set(artifact_names)):
            raise ValueError("locked artifact names must be unique")
        if len(artifact_paths) != len(set(artifact_paths)):
            raise ValueError("locked artifact paths must be unique")
        if {model.slot for model in self.models} != {
            "model_1",
            "model_2",
            "model_3",
        }:
            raise ValueError("experiment lock requires all three model slots")
        if self.status == "frozen":
            if self.frozen_at is None:
                raise ValueError("a frozen experiment lock requires frozen_at")
            if self.unresolved_fields:
                raise ValueError(
                    "a frozen experiment lock cannot contain unresolved placeholders"
                )
        else:
            if self.frozen_at is not None:
                raise ValueError("a template lock cannot contain frozen_at")
            unexpected = [
                path
                for path in self.unresolved_fields
                if not (
                    (
                        path.startswith("lock.private_artifacts[")
                        and path.endswith(".sha256")
                    )
                    or (
                        path.startswith("lock.models[")
                        and path.rsplit(".", maxsplit=1)[-1]
                        in {
                            "tag",
                            "digest",
                            "quantization",
                            "advertised_context_length",
                        }
                    )
                    or path == "lock.environment.runtime"
                    or path == "lock.methodology.resolved_subsets"
                )
            ]
            if unexpected:
                raise ValueError(
                    "template has unresolved methodological fields outside the "
                    f"approved input/runtime set: {', '.join(unexpected)}"
                )
        return self
