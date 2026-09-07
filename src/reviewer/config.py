"""Versioned, fail-closed experiment configuration."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Literal

import yaml
from pydantic import Field, model_validator

from .schemas.common import StrictModel
from .schemas.reference import EvaluationScope


EXPERIMENT_CONFIG_VERSION = "experiment-config-v1.5.0"
EVALUATOR_VERSION = "deterministic-matcher-v1.0.0"
EVALUATION_PROMPT_VERSION = "evaluation-review-v1.0.0"
CALIBRATION_POOL_ID = "private-drive-calibration-15-v1"
MODEL_SLOT_NAMES = ("model_1", "model_2", "model_3")
MODEL_ENVIRONMENT_VARIABLES = {
    "model_1": "OLLAMA_MODEL_1",
    "model_2": "OLLAMA_MODEL_2",
    "model_3": "OLLAMA_MODEL_3",
}

MODEL_PLACEHOLDER = re.compile(r"^\$\{(?P<name>[A-Z][A-Z0-9_]*)\}$")

PreprocessKind = Literal["raw", "static_analysis", "context_reduction"]
PromptKind = Literal["zero_shot", "few_shot"]
ModelSlotName = Literal["model_1", "model_2", "model_3"]
ResearchQuestion = Literal["PRIMARY", "ABLATION", "STABILITY", "SMOKE"]
ExecutionOrder = Literal["sequential", "randomized", "counterbalanced"]
SampleSelection = Literal["all", "seeded", "length_stratified"]
LengthBandName = Literal["short", "medium", "long"]


class ModelSlots(StrictModel):
    """Three explicit slots whose tags are supplied only after hardware selection."""

    model_1: str = "${OLLAMA_MODEL_1}"
    model_2: str = "${OLLAMA_MODEL_2}"
    model_3: str = "${OLLAMA_MODEL_3}"

    @model_validator(mode="after")
    def validate_slots(self) -> "ModelSlots":
        values = self.model_dump()
        for slot, value in values.items():
            if not value or value != value.strip() or any(char.isspace() for char in value):
                raise ValueError(f"{slot} must be a non-empty Ollama tag without whitespace")
            placeholder = MODEL_PLACEHOLDER.fullmatch(value)
            expected = MODEL_ENVIRONMENT_VARIABLES[slot]
            if placeholder is not None and placeholder.group("name") != expected:
                raise ValueError(f"{slot} placeholder must be ${{{expected}}}")
        if len(set(values.values())) != len(values):
            raise ValueError("model slots must be distinct")
        return self

    def resolve(
        self,
        used_slots: set[str],
        *,
        environ: Mapping[str, str] | None = None,
        require_resolved: bool,
    ) -> tuple[dict[str, str], tuple[str, ...]]:
        environment = os.environ if environ is None else environ
        resolved: dict[str, str] = {}
        missing: list[str] = []
        for slot, configured in self.model_dump().items():
            if slot not in used_slots:
                continue
            placeholder = MODEL_PLACEHOLDER.fullmatch(configured)
            if placeholder is None:
                value = configured
            else:
                variable = placeholder.group("name")
                value = environment.get(variable, "").strip()
                if not value:
                    missing.append(variable)
                    value = configured
            if any(char.isspace() for char in value):
                raise ValueError(f"resolved model tag for {slot} contains whitespace")
            resolved[slot] = value
        if require_resolved and missing:
            names = ", ".join(sorted(missing))
            raise ValueError(f"unresolved model slots; set environment variables: {names}")
        concrete = [value for value in resolved.values() if MODEL_PLACEHOLDER.fullmatch(value) is None]
        if len(concrete) != len(set(concrete)):
            raise ValueError("resolved model tags must be distinct")
        return resolved, tuple(sorted(missing))


class DecodingSettings(StrictModel):
    """Ollama settings held constant across all variants in one experiment."""

    temperature: Literal[0.0] = 0.0
    seed: Literal[42] = 42
    num_ctx: int = Field(default=8192, ge=2048, le=131_072)
    num_predict: int = Field(default=2048, ge=256, le=16_384)
    top_k: int = Field(default=40, ge=0, le=1000)
    top_p: float = Field(default=0.9, gt=0.0, le=1.0)
    min_p: float = Field(default=0.0, ge=0.0, le=1.0)
    repeat_penalty: float = Field(default=1.1, ge=0.0, le=2.0)

    @model_validator(mode="after")
    def validate_context_budget(self) -> "DecodingSettings":
        if self.num_predict >= self.num_ctx:
            raise ValueError("num_predict must be smaller than num_ctx")
        return self

    def ollama_options(self) -> dict[str, int | float]:
        return self.model_dump()


class ContextPolicy(StrictModel):
    """Conservative common budget; overflow is excluded rather than hidden."""

    max_source_chars: int = Field(default=60_000, ge=1_000)
    max_prompt_chars: int = Field(default=90_000, ge=2_000)
    overflow_policy: Literal["exclude"] = "exclude"


class ExecutionSettings(StrictModel):
    repetitions: int = Field(default=1, ge=1, le=20)
    warmup_runs: int = Field(default=1, ge=0, le=5)
    sample_timeout_s: float = Field(default=300.0, ge=1.0, le=3600.0)
    transport_retries: int = Field(default=2, ge=0, le=8)
    retry_backoff_s: float = Field(default=1.0, ge=0.0, le=60.0)
    checkpoint_every: int = Field(default=1, ge=1, le=1000)
    order: ExecutionOrder = "counterbalanced"
    order_seed: int = 20260830
    continue_after_task_failure: bool = False


class RunVariant(StrictModel):
    name: str = Field(min_length=2, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    model_slot: ModelSlotName
    preprocess: PreprocessKind
    prompt: PromptKind


class ExperimentConfig(StrictModel):
    schema_version: Literal["experiment-config-v1.5.0"]
    name: str = Field(min_length=2, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    research_question: ResearchQuestion
    description: str = ""
    samples_path: str = "data/dataset/raw/samples.jsonl"
    references_path: str | None = (
        "data/dataset/reference/benchmark/reference-v1.jsonl"
    )
    score_predictions: bool = True
    expected_sample_count: int = Field(default=200, ge=1)
    sample_selection: SampleSelection = "all"
    sample_limit: int | None = Field(default=None, ge=1)
    sample_selection_seed: int = 20260830
    evaluation_scopes: list[EvaluationScope] = Field(
        default_factory=lambda: [EvaluationScope.CORE]
    )
    output_dir: str = "experiments/results/run"
    experiment_lock_path: str | None = None
    token_census_path: str | None = None
    analysis_views_path: str | None = None
    prompt_version: Literal["evaluation-review-v1.0.0"]
    evaluator_version: Literal["deterministic-matcher-v1.0.0"]
    calibration_pool_id: Literal["private-drive-calibration-15-v1"] | None = None
    model_slots: ModelSlots = Field(default_factory=ModelSlots)
    decoding: DecodingSettings = Field(default_factory=DecodingSettings)
    context: ContextPolicy = Field(default_factory=ContextPolicy)
    execution: ExecutionSettings = Field(default_factory=ExecutionSettings)
    diagnostic_context_overflow_bands: list[LengthBandName] = Field(
        default_factory=list
    )
    allow_diagnostic_output_failures: bool = False
    variants: list[RunVariant] = Field(min_length=1)

    @property
    def used_model_slots(self) -> set[str]:
        return {variant.model_slot for variant in self.variants}

    @model_validator(mode="after")
    def validate_frozen_design(self) -> "ExperimentConfig":
        variant_names = [variant.name for variant in self.variants]
        if len(variant_names) != len(set(variant_names)):
            raise ValueError("variant names must be unique")
        if len(self.evaluation_scopes) != len(set(self.evaluation_scopes)):
            raise ValueError("evaluation_scopes must be unique")
        if EvaluationScope.EXCLUDED in self.evaluation_scopes:
            raise ValueError("excluded samples cannot enter experiment scoring")
        if self.sample_limit is not None and self.sample_limit > self.expected_sample_count:
            raise ValueError("sample_limit cannot exceed expected_sample_count")
        if self.sample_selection == "all" and self.sample_limit is not None:
            raise ValueError("sample_limit requires a non-all sample_selection")
        if self.sample_selection != "all" and self.sample_limit is None:
            raise ValueError("seeded selections require sample_limit")
        if (
            self.sample_selection == "length_stratified"
            and self.sample_limit != 3
        ):
            raise ValueError(
                "length_stratified hardware smoke requires exactly three samples"
            )
        if (
            self.research_question != "SMOKE"
            and self.experiment_lock_path is None
        ):
            raise ValueError("scored configurations require experiment_lock_path")
        if (
            self.research_question != "SMOKE"
            and self.token_census_path is None
        ):
            raise ValueError("scored configurations require token_census_path")
        if self.score_predictions and self.references_path is None:
            raise ValueError("scored configurations require references_path")
        if not self.score_predictions and self.research_question != "SMOKE":
            raise ValueError("only SMOKE configs may disable prediction scoring")
        if not self.score_predictions and self.references_path is not None:
            raise ValueError("unscored smoke configs must not load references")
        if self.diagnostic_context_overflow_bands and (
            self.research_question != "SMOKE" or self.score_predictions
        ):
            raise ValueError(
                "context-overflow capacity records are limited to unscored smoke"
            )
        if self.allow_diagnostic_output_failures and (
            self.research_question != "SMOKE" or self.score_predictions
        ):
            raise ValueError(
                "diagnostic output failures are limited to unscored smoke"
            )
        if len(self.diagnostic_context_overflow_bands) != len(
            set(self.diagnostic_context_overflow_bands)
        ):
            raise ValueError("diagnostic context-overflow bands must be unique")

        uses_few_shot = any(variant.prompt == "few_shot" for variant in self.variants)
        if uses_few_shot and self.calibration_pool_id is None:
            raise ValueError("few-shot variants require the frozen calibration_pool_id")
        if not uses_few_shot and self.calibration_pool_id is not None:
            raise ValueError("zero-shot-only configs must not set calibration_pool_id")

        all_slots = set(MODEL_SLOT_NAMES)
        if self.research_question == "PRIMARY":
            expected = {
                (slot, preprocess, prompt)
                for slot in MODEL_SLOT_NAMES
                for preprocess, prompt in (
                    ("raw", "zero_shot"),
                    ("raw", "few_shot"),
                    ("static_analysis", "zero_shot"),
                )
            }
            observed = {
                (variant.model_slot, variant.preprocess, variant.prompt)
                for variant in self.variants
            }
            if len(self.variants) != 9 or observed != expected:
                raise ValueError(
                    "PRIMARY requires exactly nine unique model/condition cells"
                )
            if self.analysis_views_path is None:
                raise ValueError("PRIMARY requires analysis_views_path")
        elif self.research_question == "STABILITY":
            if (
                len(self.variants) != 3
                or self.used_model_slots != all_slots
                or any(
                    variant.preprocess != "raw" or variant.prompt != "zero_shot"
                    for variant in self.variants
                )
            ):
                raise ValueError(
                    "STABILITY requires all three model slots "
                    "under the raw zero-shot baseline"
                )
        elif self.research_question == "ABLATION":
            if (
                len(self.variants) != 2
                or self.used_model_slots != {"model_1"}
                or {variant.preprocess for variant in self.variants}
                != {"raw", "context_reduction"}
                or any(variant.prompt != "zero_shot" for variant in self.variants)
            ):
                raise ValueError(
                    "ablation requires model_1 and raw/context-reduction variants"
                )
        elif self.research_question == "SMOKE":
            if len(self.variants) > 3:
                raise ValueError("smoke configs support at most one variant per model slot")
            if len(self.used_model_slots) != len(self.variants):
                raise ValueError("smoke variants must use distinct model slots")
        return self


class AnalysisContrast(StrictModel):
    name: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    first: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    second: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")

    @model_validator(mode="after")
    def validate_distinct_variants(self) -> "AnalysisContrast":
        if self.first == self.second:
            raise ValueError("contrast variants must be distinct")
        return self


class ResearchQuestionView(StrictModel):
    common_subset: Literal["view", "contrast"]
    variants: list[str] = Field(min_length=2)
    contrasts: list[AnalysisContrast] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_view(self) -> "ResearchQuestionView":
        if len(self.variants) != len(set(self.variants)):
            raise ValueError("view variants must be unique")
        names = [contrast.name for contrast in self.contrasts]
        if len(names) != len(set(names)):
            raise ValueError("contrast names must be unique within a view")
        known = set(self.variants)
        if any(
            contrast.first not in known or contrast.second not in known
            for contrast in self.contrasts
        ):
            raise ValueError("contrasts may reference only variants in their view")
        return self


class PrimaryAnalysisViews(StrictModel):
    schema_version: Literal["primary-analysis-views-v1.0.0"]
    source_experiment: Literal["primary_matrix"]
    views: dict[Literal["RQ1", "RQ2", "RQ3"], ResearchQuestionView]

    @model_validator(mode="after")
    def validate_all_questions(self) -> "PrimaryAnalysisViews":
        if set(self.views) != {"RQ1", "RQ2", "RQ3"}:
            raise ValueError("primary analysis requires exactly RQ1, RQ2, and RQ3")
        return self


def load_experiment_config(path: str | Path) -> ExperimentConfig:
    """Load a config without environment interpolation or permissive coercion."""

    config_path = Path(path)
    try:
        raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    except OSError as error:
        raise FileNotFoundError(f"cannot read experiment config: {config_path}") from error
    if not isinstance(raw, dict):
        raise ValueError(f"{config_path}: expected a YAML object")
    return ExperimentConfig.model_validate(raw)


def load_primary_analysis_views(path: str | Path) -> PrimaryAnalysisViews:
    view_path = Path(path)
    raw = yaml.safe_load(view_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"{view_path}: expected a YAML object")
    return PrimaryAnalysisViews.model_validate(raw)


def validate_primary_analysis_views(
    config: ExperimentConfig,
    views: PrimaryAnalysisViews,
) -> None:
    if config.research_question != "PRIMARY":
        raise ValueError("primary analysis views require a PRIMARY config")
    if views.source_experiment != config.name:
        raise ValueError("analysis views target another source experiment")
    variant_by_name = {variant.name: variant for variant in config.variants}
    referenced = {
        variant for view in views.views.values() for variant in view.variants
    }
    if referenced != set(variant_by_name):
        raise ValueError("analysis views must cover every PRIMARY variant")

    baseline_by_slot = {
        variant.model_slot: variant.name
        for variant in config.variants
        if variant.preprocess == "raw" and variant.prompt == "zero_shot"
    }
    few_by_slot = {
        variant.model_slot: variant.name
        for variant in config.variants
        if variant.preprocess == "raw" and variant.prompt == "few_shot"
    }
    static_by_slot = {
        variant.model_slot: variant.name
        for variant in config.variants
        if variant.preprocess == "static_analysis"
        and variant.prompt == "zero_shot"
    }
    expected_variants = {
        "RQ1": set(baseline_by_slot.values()),
        "RQ2": set(baseline_by_slot.values()) | set(few_by_slot.values()),
        "RQ3": set(baseline_by_slot.values()) | set(static_by_slot.values()),
    }
    for name, expected in expected_variants.items():
        if set(views.views[name].variants) != expected:
            raise ValueError(f"{name} view contains the wrong condition variants")
    if (
        views.views["RQ1"].common_subset != "view"
        or views.views["RQ2"].common_subset != "contrast"
        or views.views["RQ3"].common_subset != "contrast"
    ):
        raise ValueError("RQ common-subset policies do not match frozen design")

    observed_rq1 = {
        frozenset((contrast.first, contrast.second))
        for contrast in views.views["RQ1"].contrasts
    }
    expected_rq1 = {
        frozenset((first, second))
        for index, first in enumerate(baseline_by_slot.values())
        for second in list(baseline_by_slot.values())[index + 1 :]
    }
    if observed_rq1 != expected_rq1:
        raise ValueError("RQ1 must contain all three pairwise baseline contrasts")
    for name, treatments in (("RQ2", few_by_slot), ("RQ3", static_by_slot)):
        observed = {
            (contrast.first, contrast.second)
            for contrast in views.views[name].contrasts
        }
        expected = {
            (treatments[slot], baseline_by_slot[slot])
            for slot in MODEL_SLOT_NAMES
        }
        if observed != expected:
            raise ValueError(f"{name} contrasts must pair treatment with shared baseline")
