from __future__ import annotations

import json

import pytest
import requests

from src.reviewer.ollama_client import (
    OllamaClient,
    OllamaContextOverflowError,
    OllamaProtocolError,
    OllamaTransportError,
)


class FakeResponse:
    def __init__(self, status_code: int, payload: object, text: str = ""):
        self.status_code = status_code
        self._payload = payload
        self.text = text

    def json(self):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


def test_client_retries_only_transient_http_failures(monkeypatch):
    responses = [
        FakeResponse(503, {"error": "busy"}, "busy"),
        FakeResponse(200, {"version": "0.11.0"}),
    ]
    calls = []

    def fake_request(*args, **kwargs):
        calls.append((args, kwargs))
        return responses.pop(0)

    monkeypatch.setattr("src.reviewer.ollama_client.requests.request", fake_request)
    client = OllamaClient("http://127.0.0.1:11434")
    data, attempts = client._request(
        "GET",
        "/api/version",
        timeout_s=5,
        retries=1,
        retry_backoff_s=0,
    )
    assert data["version"] == "0.11.0"
    assert attempts == 2
    assert len(calls) == 2


def test_client_does_not_retry_permanent_or_protocol_failures(monkeypatch):
    calls = 0

    def permanent(*_args, **_kwargs):
        nonlocal calls
        calls += 1
        return FakeResponse(400, {"error": "bad request"}, "bad request")

    monkeypatch.setattr("src.reviewer.ollama_client.requests.request", permanent)
    client = OllamaClient("http://127.0.0.1:11434")
    with pytest.raises(OllamaProtocolError, match="HTTP 400"):
        client._request("GET", "/api/tags", timeout_s=5, retries=3)
    assert calls == 1

    monkeypatch.setattr(
        "src.reviewer.ollama_client.requests.request",
        lambda *_args, **_kwargs: FakeResponse(200, ValueError("bad json")),
    )
    with pytest.raises(OllamaProtocolError, match="invalid JSON"):
        client._request("GET", "/api/tags", timeout_s=5, retries=3)


def test_context_overflow_is_structured_and_never_retried(monkeypatch):
    calls = 0

    def overflow(*_args, **_kwargs):
        nonlocal calls
        calls += 1
        return FakeResponse(
            400,
            {
                "error": {
                    "message": "the input length exceeds the context length",
                    "code": 400,
                    "type": "exceed_context_size_error",
                    "n_prompt_tokens": 7_220,
                    "n_ctx": 6_656,
                }
            },
        )

    monkeypatch.setattr("src.reviewer.ollama_client.requests.request", overflow)
    client = OllamaClient("http://127.0.0.1:11434")
    with pytest.raises(OllamaContextOverflowError) as captured:
        client._request("POST", "/api/chat", timeout_s=5, retries=3)
    assert captured.value.prompt_tokens == 7_220
    assert captured.value.context_length == 6_656
    assert captured.value.attempts == 1
    assert calls == 1


@pytest.mark.parametrize(
    "encoded_detail",
    [
        json.dumps(
            {
                "error": {
                    "code": 400,
                    "message": (
                        "request (50223 tokens) exceeds the available context "
                        "size (32768 tokens), try increasing it"
                    ),
                    "type": "exceed_context_size_error",
                    "n_prompt_tokens": 50_223,
                    "n_ctx": 32_768,
                }
            }
        ),
        json.dumps(
            {
                "code": 400,
                "type": "exceed_context_size_error",
                "n_prompt_tokens": 50_223,
                "n_ctx": 32_768,
            }
        ),
    ],
)
def test_string_encoded_context_overflow_is_structured(
    monkeypatch,
    encoded_detail,
):
    calls = 0

    def overflow(*_args, **_kwargs):
        nonlocal calls
        calls += 1
        return FakeResponse(400, {"error": encoded_detail})

    monkeypatch.setattr("src.reviewer.ollama_client.requests.request", overflow)
    with pytest.raises(OllamaContextOverflowError) as captured:
        OllamaClient("http://127.0.0.1:11434")._request(
            "POST",
            "/api/chat",
            timeout_s=5,
            retries=3,
        )
    assert captured.value.prompt_tokens == 50_223
    assert captured.value.context_length == 32_768
    assert captured.value.attempts == 1
    assert calls == 1


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ({"error": "{not-json"}, "invalid JSON error envelope"),
        ({"error": "[]"}, "non-object JSON error envelope"),
        (
            {
                "error": json.dumps(
                    {
                        "error": {
                            "type": "exceed_context_size_error",
                            "n_prompt_tokens": "50223",
                            "n_ctx": 32_768,
                        }
                    }
                )
            },
            "lacks valid token facts",
        ),
        (
            {
                "error": {
                    "type": "exceed_context_size_error",
                    "n_prompt_tokens": 50_223,
                    "n_ctx": 0,
                }
            },
            "lacks valid token facts",
        ),
    ],
)
def test_malformed_context_error_envelopes_remain_protocol_failures(
    monkeypatch,
    payload,
    message,
):
    calls = 0

    def invalid(*_args, **_kwargs):
        nonlocal calls
        calls += 1
        return FakeResponse(400, payload)

    monkeypatch.setattr("src.reviewer.ollama_client.requests.request", invalid)
    with pytest.raises(OllamaProtocolError, match=message):
        OllamaClient("http://127.0.0.1:11434")._request(
            "POST",
            "/api/chat",
            timeout_s=5,
            retries=3,
        )
    assert calls == 1


def test_unrelated_and_oversized_context_error_envelopes_fail_closed(
    monkeypatch,
):
    responses = [
        FakeResponse(400, {"error": '{"error":{"type":"unrelated"}}'}),
        FakeResponse(400, {"error": "{" + ("x" * 16_384)}),
    ]

    monkeypatch.setattr(
        "src.reviewer.ollama_client.requests.request",
        lambda *_args, **_kwargs: responses.pop(0),
    )
    client = OllamaClient("http://127.0.0.1:11434")
    with pytest.raises(OllamaProtocolError, match="HTTP 400"):
        client._request("POST", "/api/chat", timeout_s=5, retries=3)
    with pytest.raises(OllamaProtocolError, match="oversized JSON error envelope"):
        client._request("POST", "/api/chat", timeout_s=5, retries=3)


def test_client_exhausts_transient_connection_retries(monkeypatch):
    calls = 0

    def disconnected(*_args, **_kwargs):
        nonlocal calls
        calls += 1
        raise requests.ConnectionError("offline")

    monkeypatch.setattr("src.reviewer.ollama_client.requests.request", disconnected)
    client = OllamaClient("http://127.0.0.1:11434")
    with pytest.raises(OllamaTransportError) as captured:
        client._request(
            "GET",
            "/api/tags",
            timeout_s=5,
            retries=2,
            retry_backoff_s=0,
        )
    assert captured.value.attempts == 3
    assert calls == 3


def test_running_model_reports_partial_gpu_offload(monkeypatch):
    monkeypatch.setattr(
        "src.reviewer.ollama_client.requests.request",
        lambda *_args, **_kwargs: FakeResponse(
            200,
            {
                "models": [
                    {
                        "name": "model:tag",
                        "digest": "abc",
                        "size": 6_000_000_000,
                        "size_vram": 4_000_000_000,
                        "context_length": 8192,
                    }
                ]
            },
        ),
    )
    placement = OllamaClient("http://127.0.0.1:11434").inspect_running_model(
        "model:tag"
    )
    assert placement.processor == "partial_gpu_cpu"
    assert placement.vram_fraction == pytest.approx(2 / 3)


def test_chat_latency_uses_successful_ollama_duration(monkeypatch):
    chat_payload = None

    def fake_request(_method, url, **_kwargs):
        nonlocal chat_payload
        if url.endswith("/api/chat"):
            chat_payload = _kwargs["json"]
            return FakeResponse(
                200,
                {
                    "message": {"content": "{}"},
                    "done": True,
                    "done_reason": "stop",
                    "total_duration": 2_500_000_000,
                    "eval_duration": 1_000_000_000,
                    "load_duration": 500_000_000,
                    "prompt_eval_duration": 500_000_000,
                    "prompt_eval_count": 10,
                    "eval_count": 5,
                },
            )
        return FakeResponse(
            200,
            {
                "models": [
                    {
                        "name": "model:tag",
                        "digest": "digest",
                        "size": 100,
                        "size_vram": 100,
                        "context_length": 8192,
                    }
                ]
            },
        )

    monkeypatch.setattr("src.reviewer.ollama_client.requests.request", fake_request)
    response = OllamaClient("http://127.0.0.1:11434").chat_json(
        "model:tag",
        "system",
        "user",
        options={"num_ctx": 8192},
        json_schema={"type": "object"},
        timeout_s=10,
        retries=0,
        retry_backoff_s=0,
    )
    assert response.total_duration_s == 2.5
    assert response.placement is not None
    assert chat_payload is not None
    assert chat_payload["truncate"] is False


def test_token_census_uses_one_token_at_safe_context(monkeypatch):
    payload = None

    def fake_request(_method, url, **kwargs):
        nonlocal payload
        assert url.endswith("/api/chat")
        payload = kwargs["json"]
        return FakeResponse(
            200,
            {
                "message": {"content": "{"},
                "done": True,
                "prompt_eval_count": 6_362,
                "eval_count": 1,
                "total_duration": 1,
            },
        )

    monkeypatch.setattr("src.reviewer.ollama_client.requests.request", fake_request)
    count = OllamaClient("http://127.0.0.1:11434").count_prompt_tokens(
        "model:tag",
        "system",
        "user",
        options={"num_ctx": 8192, "num_predict": 1536, "seed": 42},
        json_schema={"type": "object"},
        probe_context_length=16_384,
        timeout_s=10,
    )
    assert count == 6_362
    assert payload is not None
    assert payload["truncate"] is False
    assert payload["options"]["num_ctx"] == 16_384
    assert payload["options"]["num_predict"] == 1
    assert payload["options"]["seed"] == 42
