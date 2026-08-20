"""Thin Ollama HTTP client. Uses /api/chat with format='json' for reliable JSON."""
from __future__ import annotations
import json
import os
import time
from dataclasses import dataclass
from typing import Optional
import requests
from dotenv import load_dotenv

load_dotenv()


@dataclass
class OllamaResponse:
    content: str
    prompt_eval_count: int
    eval_count: int
    total_duration_s: float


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
    ) -> OllamaResponse:
        """Call the model and force JSON output."""
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "format": "json",
            "stream": False,
            "options": {"temperature": temperature},
        }
        t0 = time.time()
        r = requests.post(f"{self.host}/api/chat", json=payload, timeout=self.timeout)
        r.raise_for_status()
        data = r.json()
        return OllamaResponse(
            content=data["message"]["content"],
            prompt_eval_count=data.get("prompt_eval_count", 0),
            eval_count=data.get("eval_count", 0),
            total_duration_s=time.time() - t0,
        )

    def ensure_model(self, model: str) -> None:
        """Pull model if missing (no-op if already present)."""
        tags = requests.get(f"{self.host}/api/tags", timeout=30).json()
        names = [m["name"] for m in tags.get("models", [])]
        if model not in names and not any(n.startswith(model) for n in names):
            print(f"[ollama] pulling {model} ...")
            requests.post(f"{self.host}/api/pull", json={"name": model}, timeout=None)
