"""Frozen experiment configuration models."""

from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from .schemas.common import StrictModel
from .schemas.reference import EvaluationScope


EXPERIMENT_CONFIG_VERSION = "experiment-config-v1.0.0"
EVALUATOR_VERSION = "deterministic-matcher-v1.0.0"
EVALUATION_PROMPT_VERSION = "evaluation-review-v1.0.0"
CALIBRATION_POOL_ID = "private-drive-calibration-15-v1"
FROZEN_MODELS = {
    "qwen2.5-coder:7b",
    "codellama:7b-instruct",
    "llama3.1:8b",
}

PreprocessKind = Literal["raw", "static_analysis", "context_reduction"]
PromptKind = Literal["zero_shot", "few_shot"]
ResearchQuestion = Literal["RQ1", "RQ2", "RQ3", "ABLATION"]


class RunVariant(StrictModel):
    name: str = Field(min_length=2)
    model: str = Field(min_length=2)
    preprocess: PreprocessKind
    prompt: PromptKind
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    seed: int = 42


class ExperimentConfig(StrictModel):
    schema_version: Literal["experiment-config-v1.0.0"]
    name: str = Field(min_length=2)
    research_question: ResearchQuestion
    description: str = ""
    samples_path: str = "data/dataset/raw/samples.jsonl"
    references_path: str = "data/dataset/adjudicated/reference-v1.jsonl"
    evaluation_scopes: list[EvaluationScope] = Field(
        default_factory=lambda: [EvaluationScope.CORE]
    )
    output_csv: str = "experiments/results/results.csv"
    output_jsonl: str = "experiments/results/predictions.jsonl"
    repetitions: int = Field(default=1, ge=1, le=20)
    prompt_version: Literal["evaluation-review-v1.0.0"]
    evaluator_version: Literal["deterministic-matcher-v1.0.0"]
    calibration_pool_id: Literal["private-drive-calibration-15-v1"] | None = None
    variants: list[RunVariant] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_frozen_design(self) -> "ExperimentConfig":
        variant_names = [variant.name for variant in self.variants]
        if len(variant_names) != len(set(variant_names)):
            raise ValueError("variant names must be unique")
        if len(self.evaluation_scopes) != len(set(self.evaluation_scopes)):
            raise ValueError("evaluation_scopes must be unique")
        if EvaluationScope.EXCLUDED in self.evaluation_scopes:
            raise ValueError("excluded samples cannot enter experiment scoring")
        if self.output_csv == self.output_jsonl:
            raise ValueError("CSV metrics and JSONL predictions require separate paths")
        if any(
            variant.temperature != 0.0 or variant.seed != 42
            for variant in self.variants
        ):
            raise ValueError("frozen research variants require temperature=0 and seed=42")
        uses_few_shot = any(variant.prompt == "few_shot" for variant in self.variants)
        if uses_few_shot and self.calibration_pool_id is None:
            raise ValueError("few-shot variants require the frozen calibration_pool_id")
        if not uses_few_shot and self.calibration_pool_id is not None:
            raise ValueError("zero-shot-only configs must not set calibration_pool_id")
        if self.research_question == "RQ1":
            if (
                len(self.variants) != 3
                or {variant.model for variant in self.variants} != FROZEN_MODELS
                or any(
                    variant.preprocess != "raw" or variant.prompt != "zero_shot"
                    for variant in self.variants
                )
            ):
                raise ValueError("RQ1 requires three models under the raw zero-shot baseline")
        elif self.research_question == "RQ2":
            expected = {
                (model, prompt)
                for model in FROZEN_MODELS
                for prompt in ("zero_shot", "few_shot")
            }
            observed = {(variant.model, variant.prompt) for variant in self.variants}
            if (
                len(self.variants) != 6
                or observed != expected
                or any(variant.preprocess != "raw" for variant in self.variants)
            ):
                raise ValueError("RQ2 requires paired raw zero/few-shot runs per model")
        elif self.research_question == "RQ3":
            expected = {
                (model, preprocess)
                for model in FROZEN_MODELS
                for preprocess in ("raw", "static_analysis")
            }
            observed = {
                (variant.model, variant.preprocess) for variant in self.variants
            }
            if (
                len(self.variants) != 6
                or observed != expected
                or any(variant.prompt != "zero_shot" for variant in self.variants)
            ):
                raise ValueError("RQ3 requires paired raw/static zero-shot runs per model")
        elif (
            len(self.variants) != 2
            or {variant.model for variant in self.variants} != {"qwen2.5-coder:7b"}
            or {variant.preprocess for variant in self.variants}
            != {"raw", "context_reduction"}
            or any(variant.prompt != "zero_shot" for variant in self.variants)
        ):
            raise ValueError("ablation requires one anchor model and two context variants")
        return self
