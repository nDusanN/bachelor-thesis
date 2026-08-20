"""Orchestrator: code + config -> validated ReviewResult."""
from __future__ import annotations
import json
from dataclasses import dataclass
from typing import Optional
from pydantic import ValidationError
from .schemas import ReviewResult
from .ollama_client import OllamaClient, OllamaError
from .preprocessing import PREPROCESSORS
from .prompting import PROMPT_BUILDERS


@dataclass
class ReviewRun:
    result: Optional[ReviewResult]
    raw_output: str
    json_valid: bool
    schema_valid: bool
    latency_s: float
    prompt_tokens: int
    completion_tokens: int
    completion_tokens_per_second: float | None
    error: Optional[str] = None

    @property
    def valid_json(self) -> bool:
        """Compatibility alias; use json_valid and schema_valid in analysis."""

        return self.json_valid

    @property
    def is_valid(self) -> bool:
        return self.json_valid and self.schema_valid and self.result is not None


def run_review(
    code: str,
    model: str,
    preprocess: str,
    prompt: str,
    temperature: float = 0.0,
    seed: int = 42,
    client: Optional[OllamaClient] = None,
) -> ReviewRun:
    client = client or OllamaClient()
    pre = PREPROCESSORS[preprocess](code)
    system, user = PROMPT_BUILDERS[prompt](pre)

    try:
        resp = client.chat_json(
            model,
            system,
            user,
            temperature=temperature,
            seed=seed,
            json_schema=ReviewResult.model_json_schema(),
        )
    except OllamaError as error:
        return ReviewRun(
            result=None,
            raw_output="",
            json_valid=False,
            schema_valid=False,
            latency_s=0.0,
            prompt_tokens=0,
            completion_tokens=0,
            completion_tokens_per_second=None,
            error=str(error),
        )

    try:
        data = json.loads(resp.content)
    except json.JSONDecodeError as error:
        return ReviewRun(
            result=None,
            raw_output=resp.content,
            json_valid=False,
            schema_valid=False,
            latency_s=resp.total_duration_s,
            prompt_tokens=resp.prompt_eval_count,
            completion_tokens=resp.eval_count,
            completion_tokens_per_second=resp.completion_tokens_per_second,
            error=str(error),
        )

    try:
        result = ReviewResult.model_validate(data)
    except ValidationError as error:
        return ReviewRun(
            result=None,
            raw_output=resp.content,
            json_valid=True,
            schema_valid=False,
            latency_s=resp.total_duration_s,
            prompt_tokens=resp.prompt_eval_count,
            completion_tokens=resp.eval_count,
            completion_tokens_per_second=resp.completion_tokens_per_second,
            error=str(error),
        )
    return ReviewRun(
        result=result,
        raw_output=resp.content,
        json_valid=True,
        schema_valid=True,
        latency_s=resp.total_duration_s,
        prompt_tokens=resp.prompt_eval_count,
        completion_tokens=resp.eval_count,
        completion_tokens_per_second=resp.completion_tokens_per_second,
    )
