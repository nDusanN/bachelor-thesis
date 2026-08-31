"""Resumable generation of the model-specific prompt token census."""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .artifacts import atomic_write_json
from .ollama_client import OllamaClient, OllamaContextOverflowError
from .preflight import REPOSITORY_ROOT, git_snapshot, preflight_experiment
from .schemas import ReviewResult
from .schemas.census import (
    TOKEN_CENSUS_ABLATION_PROBE_CONTEXT,
    TOKEN_CENSUS_FINAL_CONTEXT,
    TOKEN_CENSUS_FINAL_OUTPUT,
    TOKEN_CENSUS_INPUT_BUDGET,
    TOKEN_CENSUS_PRIMARY_PROBE_CONTEXT,
    TOKEN_CENSUS_PROBE_OUTPUT,
    TokenCensus,
    TokenCensusEntry,
    TokenCensusModel,
    TokenCensusProbeContexts,
)
from .token_census import (
    TOKEN_CENSUS_CONFIG_PATHS,
    _expected_request,
    _public_expected,
    _sha256_canonical,
    token_census_format_sha256,
)

CENSUS_PREPARATION_RUNTIME_KEYS = frozenset(
    {
        "CLOUD_PROVIDER",
        "CLOUD_REGION",
        "CLOUD_VM_SKU",
        "CLOUD_PURCHASE_MODEL",
        "RUNPOD_HOURLY_COST_USD",
        "RUNPOD_IMAGE_REF",
        "RUNPOD_TEMPLATE_ID",
        "RUNPOD_NETWORK_VOLUME_ID",
        "OLLAMA_INSTALLER_SHA256",
        "EXPERIMENT_ENVIRONMENT_ID",
    }
)


def _preparation_environ(environment: Mapping[str, str]) -> dict[str, str]:
    """Remove runtime identity only from deterministic offline prompt preparation."""

    return {
        key: value
        for key, value in environment.items()
        if key not in CENSUS_PREPARATION_RUNTIME_KEYS
    }


def _progress_metadata(
    *,
    git_commit_sha: str,
    ollama_version: str,
    models: list[TokenCensusModel],
    expected: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "schema_version": "token-census-progress-v1.0.0",
        "git_commit_sha": git_commit_sha,
        "ollama_version": ollama_version,
        "truncate": False,
        "probe_context_lengths": {
            "primary_matrix": TOKEN_CENSUS_PRIMARY_PROBE_CONTEXT,
            "ablation_context_reduction": (
                TOKEN_CENSUS_ABLATION_PROBE_CONTEXT
            ),
        },
        "probe_output_tokens": TOKEN_CENSUS_PROBE_OUTPUT,
        "final_context_length": TOKEN_CENSUS_FINAL_CONTEXT,
        "final_output_tokens": TOKEN_CENSUS_FINAL_OUTPUT,
        "input_budget_tokens": TOKEN_CENSUS_INPUT_BUDGET,
        "format_schema_sha256": token_census_format_sha256(),
        "models": [model.model_dump(mode="json") for model in models],
        "expected_request_sha256": _sha256_canonical(
            [_public_expected(value) for value in expected]
        ),
    }


def _count_expected_prompt(
    client: OllamaClient,
    value: dict[str, Any],
    *,
    options: dict[str, int | float],
    schema: dict[str, Any],
    probe_context_length: int,
    timeout_s: float,
) -> tuple[int, bool]:
    try:
        return (
            client.count_prompt_tokens(
                value["model_tag"],
                value["system"],
                value["user"],
                options=options,
                json_schema=schema,
                probe_context_length=probe_context_length,
                timeout_s=timeout_s,
            ),
            False,
        )
    except OllamaContextOverflowError as error:
        return error.prompt_tokens, True


def generate_token_census(
    output_path: Path,
    progress_path: Path,
    *,
    client: OllamaClient | None = None,
    environ: dict[str, str] | None = None,
) -> TokenCensus:
    """Resume diagnostic one-token calls and atomically publish a complete census."""

    if output_path.exists():
        raise FileExistsError(f"token census already exists: {output_path}")
    environment = os.environ if environ is None else environ
    git = git_snapshot()
    if git.dirty:
        raise ValueError("token census requires a clean committed worktree")
    active_client = client or OllamaClient()
    ollama_version = active_client.version()
    preparation_environment = _preparation_environ(environment)

    preflights = [
        preflight_experiment(
            REPOSITORY_ROOT / config_path,
            online=False,
            environ=dict(preparation_environment),
        )
        for config_path in TOKEN_CENSUS_CONFIG_PATHS
    ]
    for result in preflights:
        decoding = result.config.decoding
        if (
            decoding.num_ctx != TOKEN_CENSUS_FINAL_CONTEXT
            or decoding.num_predict != TOKEN_CENSUS_FINAL_OUTPUT
        ):
            raise ValueError("scored config context differs from census contract")

    model_tags: dict[str, str] = {}
    for result in preflights:
        resolved, _ = result.config.model_slots.resolve(
            result.config.used_model_slots,
            environ=environment,
            require_resolved=True,
        )
        model_tags.update(resolved)
    models: list[TokenCensusModel] = []
    for slot in ("model_1", "model_2", "model_3"):
        inspected = active_client.inspect_model(model_tags[slot])
        if (
            inspected.digest is None
            or inspected.quantization_level is None
            or inspected.context_length is None
        ):
            raise ValueError(f"token census model metadata is incomplete for {slot}")
        models.append(
            TokenCensusModel(
                slot=slot,
                tag=inspected.name,
                digest=inspected.digest,
                quantization=inspected.quantization_level,
                advertised_context_length=inspected.context_length,
            )
        )

    expected: list[dict[str, Any]] = []
    for result in preflights:
        variant_by_name = {
            variant.name: variant for variant in result.config.variants
        }
        resolved, _ = result.config.model_slots.resolve(
            result.config.used_model_slots,
            environ=environment,
            require_resolved=True,
        )
        for request in result.requests:
            variant = variant_by_name[request.variant]
            expected.append(
                _expected_request(
                    experiment=result.config.name,
                    config_sha256=result.config_source_sha256,
                    variant=variant,
                    request=request,
                    prepared=result.prepared[(request.variant, request.sample_id)],
                    model_tag=resolved[variant.model_slot],
                )
            )
    expected.sort(
        key=lambda value: (
            value["experiment"],
            value["variant"],
            value["sample_id"],
        )
    )
    metadata = _progress_metadata(
        git_commit_sha=git.commit_sha,
        ollama_version=ollama_version,
        models=models,
        expected=expected,
    )
    expected_keys = {
        (value["experiment"], value["request_id"]) for value in expected
    }
    completed: dict[tuple[str, str], TokenCensusEntry] = {}
    if progress_path.exists():
        progress = json.loads(progress_path.read_text(encoding="utf-8"))
        if not isinstance(progress, dict):
            raise ValueError("token census progress is not a JSON object")
        entries_value = progress.get("entries")
        if (
            progress.get("metadata") != metadata
            or not isinstance(entries_value, list)
        ):
            raise ValueError(
                "token census progress metadata differs; preserve then remove "
                f"the stale file before restarting: {progress_path}"
            )
        for raw_entry in entries_value:
            entry = TokenCensusEntry.model_validate(raw_entry)
            key = (entry.experiment, entry.request_id)
            if key in completed:
                raise ValueError("token census progress contains duplicate entries")
            if key not in expected_keys:
                raise ValueError("token census progress contains an unknown entry")
            completed[key] = entry

    schema = ReviewResult.model_json_schema()
    result_by_experiment = {
        item.config.name: item for item in preflights
    }
    cache_probe = min(
        expected,
        key=lambda value: len(value["system"]) + len(value["user"]),
    )
    cache_probe_result = result_by_experiment[cache_probe["experiment"]]
    probe_context_lengths = {
        "primary_matrix": TOKEN_CENSUS_PRIMARY_PROBE_CONTEXT,
        "ablation_context_reduction": TOKEN_CENSUS_ABLATION_PROBE_CONTEXT,
    }
    cache_probe_counts = [
        _count_expected_prompt(
            active_client,
            cache_probe,
            options=cache_probe_result.config.decoding.ollama_options(),
            schema=schema,
            probe_context_length=probe_context_lengths[
                cache_probe["experiment"]
            ],
            timeout_s=cache_probe_result.config.execution.sample_timeout_s,
        )
        for _ in range(2)
    ]
    if any(overflow for _count, overflow in cache_probe_counts):
        raise ValueError(
            "shortest census request cannot verify prompt-count cache stability"
        )
    if cache_probe_counts[0] != cache_probe_counts[1]:
        raise ValueError(
            "Ollama prompt_eval_count is cache-sensitive; token census aborted"
        )

    for index, value in enumerate(expected, start=1):
        key = (value["experiment"], value["request_id"])
        if key in completed:
            if _public_expected(value) != completed[key].model_dump(
                mode="json",
                exclude={"prompt_tokens", "probe_context_overflow", "eligible"},
            ):
                raise ValueError("token census progress entry identity drift")
            continue
        result = result_by_experiment[value["experiment"]]
        prompt_tokens, probe_context_overflow = _count_expected_prompt(
            active_client,
            value,
            options=result.config.decoding.ollama_options(),
            schema=schema,
            probe_context_length=probe_context_lengths[value["experiment"]],
            timeout_s=result.config.execution.sample_timeout_s,
        )
        entry = TokenCensusEntry(
            **_public_expected(value),
            prompt_tokens=prompt_tokens,
            probe_context_overflow=probe_context_overflow,
            eligible=prompt_tokens <= TOKEN_CENSUS_INPUT_BUDGET,
        )
        completed[key] = entry
        atomic_write_json(
            progress_path,
            {
                "metadata": metadata,
                "entries": [
                    item.model_dump(mode="json")
                    for item in sorted(
                        completed.values(),
                        key=lambda candidate: (
                            candidate.experiment,
                            candidate.variant,
                            candidate.sample_id,
                        ),
                    )
                ],
                "completed_entries": len(completed),
                "expected_entries": len(expected),
                "last_completed_index": index,
            },
        )

    census = TokenCensus(
        schema_version="token-census-v1.0.0",
        status="complete",
        created_at=datetime.now(UTC),
        git_commit_sha=git.commit_sha,
        ollama_version=ollama_version,
        truncate=False,
        probe_context_lengths=TokenCensusProbeContexts(
            primary_matrix=TOKEN_CENSUS_PRIMARY_PROBE_CONTEXT,
            ablation_context_reduction=TOKEN_CENSUS_ABLATION_PROBE_CONTEXT,
        ),
        probe_output_tokens=TOKEN_CENSUS_PROBE_OUTPUT,
        final_context_length=TOKEN_CENSUS_FINAL_CONTEXT,
        final_output_tokens=TOKEN_CENSUS_FINAL_OUTPUT,
        input_budget_tokens=TOKEN_CENSUS_INPUT_BUDGET,
        format_schema_sha256=token_census_format_sha256(),
        models=models,
        entries=[
            completed[(value["experiment"], value["request_id"])]
            for value in expected
        ],
    )
    atomic_write_json(output_path, census.model_dump(mode="json"))
    progress_path.unlink()
    return census
