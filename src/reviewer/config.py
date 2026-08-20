"""Experiment configuration models."""
from __future__ import annotations
from typing import List, Literal
from pydantic import BaseModel

PreprocessKind = Literal["raw", "static_analysis", "context_reduction"]
PromptKind = Literal["zero_shot", "few_shot"]


class RunVariant(BaseModel):
    name: str
    model: str
    preprocess: PreprocessKind
    prompt: PromptKind
    temperature: float = 0.0


class ExperimentConfig(BaseModel):
    name: str
    description: str = ""
    samples_dir: str = "data/samples"
    ground_truth_dir: str = "data/ground_truth"
    output_csv: str = "experiments/results/results.csv"
    variants: List[RunVariant]
