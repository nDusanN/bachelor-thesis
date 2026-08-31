"""Strict local Ollama HTTP client with bounded transient retries."""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from typing import Any

import requests
from dotenv import load_dotenv


load_dotenv()

TRANSIENT_HTTP_STATUSES = {408, 425, 429, 500, 502, 503, 504}
MAX_ERROR_ENVELOPE_CHARS = 16_384


@dataclass(frozen=True)
class OllamaResponse:
    content: str
    prompt_eval_count: int
    eval_count: int
    total_duration_s: float
    eval_duration_s: float
    load_duration_s: float
    prompt_eval_duration_s: float
    done_reason: str | None
    attempts: int
    placement: OllamaPlacement | None = None
    placement_error: str | None = None

    @property
    def completion_tokens_per_second(self) -> float | None:
        if self.eval_duration_s <= 0:
            return None
        return self.eval_count / self.eval_duration_s


@dataclass(frozen=True)
class OllamaModel:
    name: str
    digest: str | None
    size: int | None
    modified_at: str | None
    family: str | None
    parameter_size: str | None
    quantization_level: str | None
    context_length: int | None


@dataclass(frozen=True)
class OllamaPlacement:
    model: str
    digest: str | None
    size_bytes: int
    size_vram_bytes: int
    context_length: int

    @property
    def vram_fraction(self) -> float:
        return self.size_vram_bytes / self.size_bytes if self.size_bytes else 0.0

    @property
    def processor(self) -> str:
        fraction = self.vram_fraction
        if fraction >= 0.995:
            return "gpu"
        if fraction <= 0.005:
            return "cpu"
        return "partial_gpu_cpu"


class OllamaError(RuntimeError):
    """Base class for explicit Ollama failures."""


class OllamaTransportError(OllamaError):
    """Network or retryable server failure after bounded retries."""

    def __init__(self, message: str, *, attempts: int):
        super().__init__(message)
        self.attempts = attempts


class OllamaProtocolError(OllamaError):
    """Permanent API/response contract failure; never retried."""


class OllamaContextOverflowError(OllamaProtocolError):
    """Ollama rejected an untruncated prompt that exceeds the active context."""

    def __init__(
        self,
        *,
        prompt_tokens: int,
        context_length: int,
        attempts: int,
    ):
        super().__init__(
            f"prompt has {prompt_tokens} tokens but active context is "
            f"{context_length} tokens"
        )
        self.prompt_tokens = prompt_tokens
        self.context_length = context_length
        self.attempts = attempts


class OllamaModelError(OllamaError):
    """Configured model is not available under the exact frozen tag."""


class OllamaClient:
    def __init__(self, host: str | None = None, timeout: float | None = None):
        self.host = (host or os.getenv("OLLAMA_HOST", "http://localhost:11434")).rstrip(
            "/"
        )
        self.timeout = (
            float(os.getenv("OLLAMA_TIMEOUT", "300")) if timeout is None else timeout
        )

    @staticmethod
    def _response_json(response: requests.Response, path: str) -> dict[str, Any]:
        try:
            value = response.json()
        except ValueError as error:
            raise OllamaProtocolError(f"{path} returned invalid JSON") from error
        if not isinstance(value, dict):
            raise OllamaProtocolError(f"{path} returned a non-object JSON response")
        return value

    @staticmethod
    def _http_400_error_detail(
        error_payload: object,
        path: str,
    ) -> dict[str, Any] | None:
        if not isinstance(error_payload, dict):
            return None
        detail = error_payload.get("error")
        if isinstance(detail, str):
            if len(detail) > MAX_ERROR_ENVELOPE_CHARS:
                raise OllamaProtocolError(
                    f"{path} returned an oversized JSON error envelope"
                )
            encoded = detail.strip()
            if not encoded.startswith(("{", "[")):
                return None
            try:
                detail = json.loads(encoded)
            except (json.JSONDecodeError, RecursionError) as error:
                raise OllamaProtocolError(
                    f"{path} returned an invalid JSON error envelope"
                ) from error
            if not isinstance(detail, dict):
                raise OllamaProtocolError(
                    f"{path} returned a non-object JSON error envelope"
                )
        if not isinstance(detail, dict):
            return None
        nested = detail.get("error")
        if isinstance(nested, dict):
            detail = nested
        return detail

    def _request(
        self,
        method: str,
        path: str,
        *,
        payload: dict[str, Any] | None = None,
        timeout_s: float | None = None,
        retries: int = 0,
        retry_backoff_s: float = 1.0,
    ) -> tuple[dict[str, Any], int]:
        budget = self.timeout if timeout_s is None else timeout_s
        deadline = time.monotonic() + budget
        attempts = 0
        last_error = "request failed"
        while attempts <= retries:
            attempts += 1
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise OllamaTransportError(
                    f"{path} exceeded the {budget:.1f}s request budget",
                    attempts=attempts - 1,
                )
            try:
                response = requests.request(
                    method,
                    f"{self.host}{path}",
                    json=payload,
                    timeout=remaining,
                )
            except (
                requests.Timeout,
                requests.ConnectionError,
                requests.exceptions.ChunkedEncodingError,
            ) as error:
                last_error = f"{type(error).__name__}: {error}"
            except requests.RequestException as error:
                raise OllamaProtocolError(f"{path} request failed permanently: {error}") from error
            else:
                if response.status_code < 400:
                    return self._response_json(response, path), attempts
                if response.status_code == 400:
                    try:
                        error_payload = response.json()
                    except ValueError:
                        error_payload = None
                    nested_error = self._http_400_error_detail(
                        error_payload,
                        path,
                    )
                    if (
                        isinstance(nested_error, dict)
                        and "exceed_context_size_error"
                        in {
                            nested_error.get("code"),
                            nested_error.get("type"),
                        }
                    ):
                        prompt_tokens = nested_error.get("n_prompt_tokens")
                        context_length = nested_error.get("n_ctx")
                        if (
                            type(prompt_tokens) is not int
                            or prompt_tokens < 1
                            or type(context_length) is not int
                            or context_length < 1
                        ):
                            raise OllamaProtocolError(
                                f"{path} context overflow lacks valid token facts"
                            )
                        raise OllamaContextOverflowError(
                            prompt_tokens=prompt_tokens,
                            context_length=context_length,
                            attempts=attempts,
                        )
                detail = response.text.strip()[:500]
                if response.status_code not in TRANSIENT_HTTP_STATUSES:
                    raise OllamaProtocolError(
                        f"{path} returned HTTP {response.status_code}: {detail}"
                    )
                last_error = f"HTTP {response.status_code}: {detail}"

            if attempts <= retries:
                delay = retry_backoff_s * (2 ** (attempts - 1))
                remaining = deadline - time.monotonic()
                if delay >= remaining:
                    break
                if delay:
                    time.sleep(delay)
        raise OllamaTransportError(
            f"{path} failed after {attempts} attempt(s): {last_error}",
            attempts=attempts,
        )

    def chat_json(
        self,
        model: str,
        system: str,
        user: str,
        *,
        options: dict[str, int | float],
        json_schema: dict[str, Any],
        timeout_s: float,
        retries: int,
        retry_backoff_s: float,
    ) -> OllamaResponse:
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "format": json_schema,
            "stream": False,
            "truncate": False,
            "options": options,
        }
        data, attempts = self._request(
            "POST",
            "/api/chat",
            payload=payload,
            timeout_s=timeout_s,
            retries=retries,
            retry_backoff_s=retry_backoff_s,
        )
        message = data.get("message")
        if not isinstance(message, dict) or not isinstance(message.get("content"), str):
            raise OllamaProtocolError("/api/chat response lacks message.content")
        if data.get("done") is not True:
            raise OllamaProtocolError("/api/chat response is not marked done")

        integer_fields = ("prompt_eval_count", "eval_count")
        for field in integer_fields:
            if not isinstance(data.get(field, 0), int) or data.get(field, 0) < 0:
                raise OllamaProtocolError(f"/api/chat has invalid {field}")
        duration_fields = (
            "total_duration",
            "eval_duration",
            "load_duration",
            "prompt_eval_duration",
        )
        for field in duration_fields:
            if not isinstance(data.get(field, 0), (int, float)) or data.get(field, 0) < 0:
                raise OllamaProtocolError(f"/api/chat has invalid {field}")
        if data.get("total_duration", 0) <= 0:
            raise OllamaProtocolError("/api/chat lacks a positive total_duration")
        done_reason = data.get("done_reason")
        if done_reason is not None and not isinstance(done_reason, str):
            raise OllamaProtocolError("/api/chat has invalid done_reason")

        placement = None
        placement_error = None
        try:
            placement = self.inspect_running_model(model)
        except OllamaError as error:
            placement_error = f"{type(error).__name__}: {error}"
        return OllamaResponse(
            content=message["content"],
            prompt_eval_count=data.get("prompt_eval_count", 0),
            eval_count=data.get("eval_count", 0),
            total_duration_s=data.get("total_duration", 0) / 1_000_000_000,
            eval_duration_s=data.get("eval_duration", 0) / 1_000_000_000,
            load_duration_s=data.get("load_duration", 0) / 1_000_000_000,
            prompt_eval_duration_s=data.get("prompt_eval_duration", 0)
            / 1_000_000_000,
            done_reason=done_reason,
            attempts=attempts,
            placement=placement,
            placement_error=placement_error,
        )

    def count_prompt_tokens(
        self,
        model: str,
        system: str,
        user: str,
        *,
        options: dict[str, int | float],
        json_schema: dict[str, Any],
        probe_context_length: int,
        timeout_s: float,
    ) -> int:
        """Run one untruncated diagnostic token and return only input token count."""

        probe_options = dict(options)
        probe_options["num_ctx"] = probe_context_length
        probe_options["num_predict"] = 1
        data, _ = self._request(
            "POST",
            "/api/chat",
            payload={
                "model": model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "format": json_schema,
                "stream": False,
                "truncate": False,
                "options": probe_options,
            },
            timeout_s=timeout_s,
            retries=0,
        )
        prompt_tokens = data.get("prompt_eval_count")
        eval_tokens = data.get("eval_count")
        if data.get("done") is not True:
            raise OllamaProtocolError(
                "/api/chat token census response is not marked done"
            )
        if (
            not isinstance(eval_tokens, int)
            or eval_tokens < 0
            or eval_tokens > 1
        ):
            raise OllamaProtocolError(
                "/api/chat token census exceeded its one-token output cap"
            )
        if not isinstance(prompt_tokens, int) or prompt_tokens < 1:
            raise OllamaProtocolError(
                "/api/chat token census lacks a positive prompt_eval_count"
            )
        return prompt_tokens

    def version(self) -> str:
        data, _ = self._request("GET", "/api/version", timeout_s=30, retries=1)
        version = data.get("version")
        if not isinstance(version, str) or not version:
            raise OllamaProtocolError("/api/version response lacks version")
        return version

    def list_models(self) -> list[dict[str, Any]]:
        data, _ = self._request("GET", "/api/tags", timeout_s=30, retries=1)
        models = data.get("models")
        if not isinstance(models, list) or any(
            not isinstance(candidate, dict) for candidate in models
        ):
            raise OllamaProtocolError("/api/tags response has invalid models")
        return models

    def inspect_model(self, model: str) -> OllamaModel:
        matched = next(
            (
                candidate
                for candidate in self.list_models()
                if candidate.get("name") == model or candidate.get("model") == model
            ),
            None,
        )
        if matched is None:
            raise OllamaModelError(
                f"required model tag {model!r} is not installed exactly; "
                "the runner never pulls models"
            )
        show, _ = self._request(
            "POST",
            "/api/show",
            payload={"model": model, "verbose": True},
            timeout_s=30,
            retries=1,
        )
        details = show.get("details")
        if details is None:
            details = matched.get("details", {})
        if not isinstance(details, dict):
            raise OllamaProtocolError("/api/show response has invalid details")
        model_info = show.get("model_info", {})
        if not isinstance(model_info, dict):
            raise OllamaProtocolError("/api/show response has invalid model_info")
        context_values = [
            value
            for key, value in model_info.items()
            if key.endswith(".context_length") and isinstance(value, int)
        ]
        if len(set(context_values)) > 1:
            raise OllamaProtocolError("/api/show exposes conflicting context lengths")
        digest = matched.get("digest")
        if not isinstance(digest, str):
            digest = show.get("digest")
        size = matched.get("size")
        modified_at = matched.get("modified_at")
        return OllamaModel(
            name=model,
            digest=digest if isinstance(digest, str) else None,
            size=size if isinstance(size, int) else None,
            modified_at=modified_at if isinstance(modified_at, str) else None,
            family=details.get("family") if isinstance(details.get("family"), str) else None,
            parameter_size=(
                details.get("parameter_size")
                if isinstance(details.get("parameter_size"), str)
                else None
            ),
            quantization_level=(
                details.get("quantization_level")
                if isinstance(details.get("quantization_level"), str)
                else None
            ),
            context_length=context_values[0] if context_values else None,
        )

    def inspect_running_model(self, model: str) -> OllamaPlacement:
        data, _ = self._request("GET", "/api/ps", timeout_s=30, retries=1)
        models = data.get("models")
        if not isinstance(models, list):
            raise OllamaProtocolError("/api/ps response has invalid models")
        matched = next(
            (
                candidate
                for candidate in models
                if isinstance(candidate, dict)
                and (
                    candidate.get("name") == model
                    or candidate.get("model") == model
                )
            ),
            None,
        )
        if matched is None:
            raise OllamaProtocolError(
                f"/api/ps did not expose placement for loaded model {model!r}"
            )
        if (
            not isinstance(matched.get("size"), int)
            or matched["size"] <= 0
            or not isinstance(matched.get("size_vram"), int)
            or matched["size_vram"] < 0
            or matched["size_vram"] > matched["size"]
            or not isinstance(matched.get("context_length"), int)
            or matched["context_length"] <= 0
        ):
            raise OllamaProtocolError("/api/ps has invalid placement fields")
        digest = matched.get("digest")
        return OllamaPlacement(
            model=model,
            digest=digest if isinstance(digest, str) else None,
            size_bytes=matched["size"],
            size_vram_bytes=matched["size_vram"],
            context_length=matched["context_length"],
        )

    def ensure_model(self, model: str) -> str | None:
        """Compatibility helper returning the exact installed model digest."""

        return self.inspect_model(model).digest
