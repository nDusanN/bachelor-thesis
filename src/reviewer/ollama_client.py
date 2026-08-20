"""Thin local Ollama HTTP client with schema-constrained JSON output."""
from __future__ import annotations
import os
import time
from dataclasses import dataclass
from typing import Any, Optional
import requests
from dotenv import load_dotenv

load_dotenv()


@dataclass
class OllamaResponse:
    content: str
    prompt_eval_count: int
    eval_count: int
    total_duration_s: float
    eval_duration_s: float

    @property
    def completion_tokens_per_second(self) -> float | None:
        if self.eval_duration_s <= 0:
            return None
        return self.eval_count / self.eval_duration_s


class OllamaError(RuntimeError):
    pass


class OllamaClient:
    def __init__(self, host: Optional[str] = None, timeout: Optional[int] = None):
        self.host = host or os.getenv("OLLAMA_HOST", "http://localhost:11434")
        self.timeout = timeout or int(os.getenv("OLLAMA_TIMEOUT", "300"))

    def chat_json(
        self,
        model: str,
        system: str,
        user: str,
        temperature: float = 0.0,
        seed: int = 42,
        json_schema: dict[str, Any] | None = None,
    ) -> OllamaResponse:
        """Call the local model and constrain output to the prediction schema."""
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "format": json_schema or "json",
            "stream": False,
            "options": {"temperature": temperature, "seed": seed},
        }
        t0 = time.time()
        try:
            response = requests.post(
                f"{self.host}/api/chat", json=payload, timeout=self.timeout
            )
            response.raise_for_status()
            data = response.json()
            content = data["message"]["content"]
        except (requests.RequestException, ValueError, KeyError, TypeError) as error:
            raise OllamaError(f"Ollama chat request failed: {error}") from error
        return OllamaResponse(
            content=content,
            prompt_eval_count=data.get("prompt_eval_count", 0),
            eval_count=data.get("eval_count", 0),
            total_duration_s=time.time() - t0,
            eval_duration_s=data.get("eval_duration", 0) / 1_000_000_000,
        )

    def ensure_model(self, model: str) -> str | None:
        """Fail explicitly when a frozen experiment model is not installed."""
        try:
            response = requests.get(f"{self.host}/api/tags", timeout=30)
            response.raise_for_status()
            tags = response.json()
        except (requests.RequestException, ValueError, TypeError) as error:
            raise OllamaError(f"Could not inspect local Ollama models: {error}") from error
        models = tags.get("models", [])
        if not isinstance(models, list):
            raise OllamaError("Ollama model list has an unexpected shape")
        matched = next(
            (
                candidate
                for candidate in models
                if isinstance(candidate, dict)
                and isinstance(candidate.get("name"), str)
                and (
                    candidate["name"] == model
                    or candidate["name"].startswith(model)
                )
            ),
            None,
        )
        if matched is None:
            raise OllamaError(
                f"Required frozen model {model!r} is not installed; install it before the run"
            )
        digest = matched.get("digest")
        return digest if isinstance(digest, str) else None
