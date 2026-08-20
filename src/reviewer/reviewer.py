"""Orchestrator: code + config -> validated ReviewResult."""
from __future__ import annotations
import json
from dataclasses import dataclass
from typing import Optional
from pydantic import ValidationError
from .schema import ReviewResult
from .ollama_client import OllamaClient
from .preprocessing import PREPROCESSORS
from .prompting import PROMPT_BUILDERS


@dataclass
class ReviewRun:
    result: Optional[ReviewResult]
    raw_output: str
    valid_json: bool
    latency_s: float
    prompt_tokens: int
    completion_tokens: int
    error: Optional[str] = None


def run_review(
    code: str,
    model: str,
    preprocess: str,
    prompt: str,
    temperature: float = 0.0,
    client: Optional[OllamaClient] = None,
) -> ReviewRun:
    client = client or OllamaClient()
    pre = PREPROCESSORS[preprocess](code)
    system, user = PROMPT_BUILDERS[prompt](pre)

    try:
        resp = client.chat_json(model, system, user, temperature=temperature)
    except Exception as e:
        return ReviewRun(None, "", False, 0.0, 0, 0, error=str(e))

    try:
        data = json.loads(resp.content)
        result = ReviewResult.model_validate(data)
        return ReviewRun(result, resp.content, True, resp.total_duration_s,
                         resp.prompt_eval_count, resp.eval_count)
    except (json.JSONDecodeError, ValidationError) as e:
        return ReviewRun(None, resp.content, False, resp.total_duration_s,
                         resp.prompt_eval_count, resp.eval_count, error=str(e))
