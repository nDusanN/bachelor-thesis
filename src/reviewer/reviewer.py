"""Prepare one review request and validate one Ollama response fail-closed."""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass

from pydantic import ValidationError

from .config import ContextPolicy, DecodingSettings
from .ollama_client import (
    OllamaClient,
    OllamaContextOverflowError,
    OllamaError,
    OllamaResponse,
    OllamaTransportError,
)
from .preprocessing import PreprocessResult, preprocess_code
from .prompting import PROMPT_BUILDERS
from .schemas import ReviewResult


@dataclass(frozen=True)
class PreparedReview:
    preprocess: str
    prompt: str
    preprocessed: PreprocessResult
    system: str
    user: str
    system_sha256: str
    user_sha256: str
    prompt_char_count: int
    prompt_byte_count: int
    excluded: bool
    exclusion_reason: str | None
    truncated: bool = False


@dataclass(frozen=True)
class ReviewRun:
    result: ReviewResult | None
    raw_output: str
    json_valid: bool
    schema_valid: bool
    latency_s: float
    prompt_tokens: int
    completion_tokens: int
    completion_tokens_per_second: float | None
    attempts: int = 0
    load_duration_s: float = 0.0
    prompt_eval_duration_s: float = 0.0
    eval_duration_s: float = 0.0
    done_reason: str | None = None
    model_size_bytes: int | None = None
    model_size_vram_bytes: int | None = None
    model_vram_fraction: float | None = None
    runtime_context_length: int | None = None
    runtime_processor: str | None = None
    runtime_model_digest: str | None = None
    placement_error: str | None = None
    error_type: str | None = None
    error: str | None = None
    capacity_prompt_tokens: int | None = None
    capacity_effective_limit: int | None = None
    capacity_limit_source: str | None = None

    @property
    def valid_json(self) -> bool:
        """Compatibility alias; use json_valid and schema_valid in analysis."""

        return self.json_valid

    @property
    def is_valid(self) -> bool:
        return (
            self.json_valid
            and self.schema_valid
            and self.result is not None
            and self.error is None
        )


def prepare_review(
    code: str,
    *,
    preprocess: str,
    prompt: str,
    context_policy: ContextPolicy | None = None,
    preprocessed: PreprocessResult | None = None,
) -> PreparedReview:
    policy = context_policy or ContextPolicy()
    prepared_code = preprocessed or preprocess_code(preprocess, code)
    if prepared_code.source_char_count > policy.max_source_chars:
        reason = (
            f"source has {prepared_code.source_char_count} characters; "
            f"limit is {policy.max_source_chars}"
        )
        system, user = "", ""
    else:
        builder = PROMPT_BUILDERS.get(prompt)
        if builder is None:
            raise ValueError(f"unknown prompt builder: {prompt!r}")
        system, user = builder(prepared_code.text)
        reason = None
    prompt_chars = len(system) + len(user)
    if reason is None and prompt_chars > policy.max_prompt_chars:
        reason = (
            f"rendered prompt has {prompt_chars} characters; "
            f"limit is {policy.max_prompt_chars}"
        )
    return PreparedReview(
        preprocess=preprocess,
        prompt=prompt,
        preprocessed=prepared_code,
        system=system,
        user=user,
        system_sha256=hashlib.sha256(system.encode("utf-8")).hexdigest(),
        user_sha256=hashlib.sha256(user.encode("utf-8")).hexdigest(),
        prompt_char_count=prompt_chars,
        prompt_byte_count=len(system.encode("utf-8")) + len(user.encode("utf-8")),
        excluded=reason is not None,
        exclusion_reason=reason,
    )


def _response_run(
    *,
    raw_output: str,
    json_valid: bool,
    schema_valid: bool,
    response: OllamaResponse | None,
    result: ReviewResult | None = None,
    error_type: str | None = None,
    error: str | None = None,
    attempts: int = 0,
    latency_s: float = 0.0,
    capacity_prompt_tokens: int | None = None,
    capacity_effective_limit: int | None = None,
    capacity_limit_source: str | None = None,
) -> ReviewRun:
    if response is None:
        return ReviewRun(
            result=result,
            raw_output=raw_output,
            json_valid=json_valid,
            schema_valid=schema_valid,
            latency_s=latency_s,
            prompt_tokens=capacity_prompt_tokens or 0,
            completion_tokens=0,
            completion_tokens_per_second=None,
            attempts=attempts,
            error_type=error_type,
            error=error,
            capacity_prompt_tokens=capacity_prompt_tokens,
            capacity_effective_limit=capacity_effective_limit,
            capacity_limit_source=capacity_limit_source,
        )
    return ReviewRun(
        result=result,
        raw_output=raw_output,
        json_valid=json_valid,
        schema_valid=schema_valid,
        latency_s=response.total_duration_s,
        prompt_tokens=response.prompt_eval_count,
        completion_tokens=response.eval_count,
        completion_tokens_per_second=response.completion_tokens_per_second,
        attempts=response.attempts,
        load_duration_s=response.load_duration_s,
        prompt_eval_duration_s=response.prompt_eval_duration_s,
        eval_duration_s=response.eval_duration_s,
        done_reason=response.done_reason,
        model_size_bytes=(
            response.placement.size_bytes if response.placement is not None else None
        ),
        model_size_vram_bytes=(
            response.placement.size_vram_bytes
            if response.placement is not None
            else None
        ),
        model_vram_fraction=(
            response.placement.vram_fraction
            if response.placement is not None
            else None
        ),
        runtime_context_length=(
            response.placement.context_length
            if response.placement is not None
            else None
        ),
        runtime_processor=(
            response.placement.processor if response.placement is not None else None
        ),
        runtime_model_digest=(
            response.placement.digest if response.placement is not None else None
        ),
        placement_error=response.placement_error,
        error_type=error_type,
        error=error,
        capacity_prompt_tokens=capacity_prompt_tokens,
        capacity_effective_limit=capacity_effective_limit,
        capacity_limit_source=capacity_limit_source,
    )


def run_prepared_review(
    prepared: PreparedReview,
    *,
    model: str,
    decoding: DecodingSettings,
    timeout_s: float,
    transport_retries: int,
    retry_backoff_s: float,
    client: OllamaClient,
    expected_model_digest: str | None = None,
    require_runtime_placement: bool = False,
) -> ReviewRun:
    if prepared.excluded:
        raise ValueError("excluded prepared reviews must not be sent to Ollama")
    started = time.monotonic()
    try:
        response = client.chat_json(
            model,
            prepared.system,
            prepared.user,
            options=decoding.ollama_options(),
            json_schema=ReviewResult.model_json_schema(),
            timeout_s=timeout_s,
            retries=transport_retries,
            retry_backoff_s=retry_backoff_s,
        )
    except OllamaError as error:
        overflow = (
            error if isinstance(error, OllamaContextOverflowError) else None
        )
        return _response_run(
            raw_output="",
            json_valid=False,
            schema_valid=False,
            response=None,
            attempts=(
                error.attempts
                if isinstance(
                    error,
                    (OllamaTransportError, OllamaContextOverflowError),
                )
                else 1
            ),
            latency_s=time.monotonic() - started,
            error_type=type(error).__name__,
            error=str(error),
            capacity_prompt_tokens=(
                overflow.prompt_tokens if overflow is not None else None
            ),
            capacity_effective_limit=(
                overflow.context_length if overflow is not None else None
            ),
            capacity_limit_source=(
                "ollama_context" if overflow is not None else None
            ),
        )
    try:
        data = json.loads(response.content)
    except json.JSONDecodeError as error:
        return _response_run(
            raw_output=response.content,
            json_valid=False,
            schema_valid=False,
            response=response,
            error_type="JSONDecodeError",
            error=str(error),
        )
    try:
        result = ReviewResult.model_validate(data)
    except ValidationError as error:
        return _response_run(
            raw_output=response.content,
            json_valid=True,
            schema_valid=False,
            response=response,
            error_type="PredictionSchemaError",
            error=str(error),
        )
    if require_runtime_placement and response.placement is None:
        return _response_run(
            raw_output=response.content,
            json_valid=True,
            schema_valid=True,
            response=response,
            result=result,
            error_type="RuntimePlacementUnavailableError",
            error=(
                "scored inference requires Ollama /api/ps placement, digest, "
                f"and runtime context verification: {response.placement_error}"
            ),
        )
    if (
        response.placement is not None
        and response.placement.context_length != decoding.num_ctx
    ):
        return _response_run(
            raw_output=response.content,
            json_valid=True,
            schema_valid=True,
            response=response,
            result=result,
            error_type="RuntimeContextMismatchError",
            error=(
                f"Ollama loaded context_length={response.placement.context_length}; "
                f"expected {decoding.num_ctx}"
            ),
        )
    if (
        expected_model_digest is not None
        and response.placement is not None
        and response.placement.digest != expected_model_digest
    ):
        return _response_run(
            raw_output=response.content,
            json_valid=True,
            schema_valid=True,
            response=response,
            result=result,
            error_type="RuntimeModelDigestMismatchError",
            error=(
                f"Ollama loaded digest {response.placement.digest!r}; "
                f"expected {expected_model_digest!r}"
            ),
        )

    line_count = prepared.preprocessed.source_line_count
    invalid_locations = [
        f"issue {index}: {issue.line_start}-{issue.line_end}"
        for index, issue in enumerate(result.issues, start=1)
        if issue.line_end > line_count
    ]
    invalid_locations.extend(
        f"quality finding {index}: {finding.line_start}-{finding.line_end}"
        for index, finding in enumerate(result.quality_findings, start=1)
        if finding.line_start is not None
        and finding.line_end is not None
        and finding.line_end > line_count
    )
    if invalid_locations:
        return _response_run(
            raw_output=response.content,
            json_valid=True,
            schema_valid=True,
            response=response,
            result=result,
            error_type="SourceCoordinateError",
            error=(
                f"prediction locations exceed the {line_count}-line source: "
                + ", ".join(invalid_locations)
            ),
        )
    prompt_budget = decoding.num_ctx - decoding.num_predict
    if response.prompt_eval_count > prompt_budget:
        return _response_run(
            raw_output=response.content,
            json_valid=True,
            schema_valid=True,
            response=response,
            result=result,
            error_type="ContextBudgetError",
            error=(
                f"model evaluated {response.prompt_eval_count} prompt tokens; "
                f"the fixed input budget is {prompt_budget}"
            ),
            capacity_prompt_tokens=response.prompt_eval_count,
            capacity_effective_limit=prompt_budget,
            capacity_limit_source="fixed_input_budget",
        )
    if response.done_reason == "length":
        return _response_run(
            raw_output=response.content,
            json_valid=True,
            schema_valid=True,
            response=response,
            result=result,
            error_type="CompletionTruncatedError",
            error="Ollama stopped at the configured output-token limit",
        )
    return _response_run(
        raw_output=response.content,
        json_valid=True,
        schema_valid=True,
        response=response,
        result=result,
    )


def run_review(
    code: str,
    model: str,
    preprocess: str,
    prompt: str,
    temperature: float = 0.0,
    seed: int = 42,
    client: OllamaClient | None = None,
) -> ReviewRun:
    """Compatibility entry point for an immediate single-file review."""

    decoding = DecodingSettings(temperature=temperature, seed=seed)
    prepared = prepare_review(code, preprocess=preprocess, prompt=prompt)
    active_client = client or OllamaClient()
    return run_prepared_review(
        prepared,
        model=model,
        decoding=decoding,
        timeout_s=active_client.timeout,
        transport_retries=0,
        retry_backoff_s=0.0,
        client=active_client,
        expected_model_digest=None,
        require_runtime_placement=False,
    )
