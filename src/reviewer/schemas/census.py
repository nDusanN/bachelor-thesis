"""Content-free model-specific prompt token census contract."""

from __future__ import annotations

from typing import Literal

from pydantic import AwareDatetime, Field, model_validator

from .common import StrictModel


TOKEN_CENSUS_SCHEMA_VERSION = "token-census-v1.0.0"
TOKEN_CENSUS_PRIMARY_PROBE_CONTEXT = 16_384
TOKEN_CENSUS_ABLATION_PROBE_CONTEXT = 32_768
TOKEN_CENSUS_PROBE_OUTPUT = 1
TOKEN_CENSUS_FINAL_CONTEXT = 8_192
TOKEN_CENSUS_FINAL_OUTPUT = 1_536
TOKEN_CENSUS_INPUT_BUDGET = (
    TOKEN_CENSUS_FINAL_CONTEXT - TOKEN_CENSUS_FINAL_OUTPUT
)


class TokenCensusModel(StrictModel):
    slot: Literal["model_1", "model_2", "model_3"]
    tag: str = Field(min_length=2)
    digest: str = Field(min_length=8)
    quantization: str = Field(min_length=2)
    advertised_context_length: int = Field(
        ge=TOKEN_CENSUS_PRIMARY_PROBE_CONTEXT
    )


class TokenCensusEntry(StrictModel):
    experiment: Literal[
        "primary_matrix",
        "ablation_context_reduction",
    ]
    config_source_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    request_id: str = Field(pattern=r"^REQ-[a-f0-9]{16}$")
    sample_id: str = Field(min_length=2)
    variant: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    model_slot: Literal["model_1", "model_2", "model_3"]
    model_tag: str = Field(min_length=2)
    system_prompt_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    user_prompt_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    prompt_tokens: int = Field(ge=1)
    probe_context_overflow: bool
    eligible: bool


class TokenCensusProbeContexts(StrictModel):
    primary_matrix: Literal[16384]
    ablation_context_reduction: Literal[32768]


class TokenCensus(StrictModel):
    schema_version: Literal["token-census-v1.0.0"]
    status: Literal["complete"]
    created_at: AwareDatetime
    git_commit_sha: str = Field(pattern=r"^[a-f0-9]{40,64}$")
    ollama_version: str = Field(min_length=1)
    truncate: Literal[False]
    probe_context_lengths: TokenCensusProbeContexts
    probe_output_tokens: Literal[1]
    final_context_length: Literal[8192]
    final_output_tokens: Literal[1536]
    input_budget_tokens: Literal[6656]
    format_schema_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    models: list[TokenCensusModel] = Field(min_length=3, max_length=3)
    entries: list[TokenCensusEntry] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_complete_census(self) -> "TokenCensus":
        if self.input_budget_tokens != (
            self.final_context_length - self.final_output_tokens
        ):
            raise ValueError("token census input budget is inconsistent")
        if {model.slot for model in self.models} != {
            "model_1",
            "model_2",
            "model_3",
        }:
            raise ValueError("token census requires all three model slots")
        contexts = self.probe_context_lengths.model_dump()
        for model in self.models:
            required_context = (
                contexts["ablation_context_reduction"]
                if model.slot == "model_1"
                else contexts["primary_matrix"]
            )
            if model.advertised_context_length < required_context:
                raise ValueError(
                    f"token census {model.slot} lacks diagnostic context capacity"
                )
        model_tags = {model.slot: model.tag for model in self.models}
        identities = [
            (entry.experiment, entry.request_id) for entry in self.entries
        ]
        if len(identities) != len(set(identities)):
            raise ValueError("token census request identities must be unique")
        if {entry.experiment for entry in self.entries} != {
            "primary_matrix",
            "ablation_context_reduction",
        }:
            raise ValueError(
                "token census must cover primary and context-ablation requests"
            )
        for entry in self.entries:
            if entry.model_tag != model_tags[entry.model_slot]:
                raise ValueError("token census entry model tag differs from slot")
            if entry.eligible != (
                entry.prompt_tokens <= self.input_budget_tokens
            ):
                raise ValueError("token census eligibility differs from budget")
        return self
