"""Generate and validate a content-free, model-specific prompt token census."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from .artifacts import canonical_json
from .config import ExperimentConfig, RunVariant
from .reviewer import PreparedReview
from .schemas import ReviewResult
from .schemas.census import TokenCensus
from .schemas.run import ModelSnapshot, RequestSnapshot


TOKEN_CENSUS_CONFIG_PATHS = (
    "experiments/configs/primary_matrix.yaml",
    "experiments/configs/ablation_context_reduction.yaml",
)
TOKEN_CENSUS_SCORED_CONFIG_PATHS = (
    TOKEN_CENSUS_CONFIG_PATHS[0],
    "experiments/configs/stability_subset.yaml",
    TOKEN_CENSUS_CONFIG_PATHS[1],
)
TOKEN_CENSUS_PRIMARY_CONFIG_PATH = TOKEN_CENSUS_CONFIG_PATHS[0]
DEFAULT_TOKEN_CENSUS_PATH = (
    "data/dataset/token_census/token-census-v1.json"
)
EXPECTED_PRIMARY_CENSUS_AGGREGATE = {
    "total_entries": 1197,
    "eligible": 1081,
    "excluded": 116,
    "probe_context_overflow_count": 0,
    "tokens": {"min": 1045, "p50": 3712, "p90": 6617.8, "max": 9340},
    "by_slot": {
        "model_1": {
            "eligible": 366,
            "excluded": 33,
            "p50": 3701,
            "p90": 6522,
            "max": 8287,
        },
        "model_2": {
            "eligible": 330,
            "excluded": 69,
            "p50": 4148,
            "p90": 7224.4,
            "max": 9340,
        },
        "model_3": {
            "eligible": 385,
            "excluded": 14,
            "p50": 3365,
            "p90": 5834.4,
            "max": 7556,
        },
    },
    "by_condition": {
        "baseline": {"eligible": 380, "excluded": 19},
        "few": {"eligible": 343, "excluded": 56},
        "static": {"eligible": 358, "excluded": 41},
    },
    "eligible_by_cell": {
        "model_1_baseline": 127,
        "model_1_few": 118,
        "model_1_static": 121,
        "model_2_baseline": 120,
        "model_2_few": 101,
        "model_2_static": 109,
        "model_3_baseline": 133,
        "model_3_few": 124,
        "model_3_static": 128,
    },
    "common_intersections": {
        "baseline_all_models": 120,
        "rq2_model_1": 118,
        "rq2_model_2": 101,
        "rq2_model_3": 124,
        "rq3_model_1": 121,
        "rq3_model_2": 109,
        "rq3_model_3": 128,
    },
    "excluded_length_bands": ["medium"],
    "short_sample_count": 19,
    "all_short_cells_eligible": True,
}
EXPECTED_ABLATION_CENSUS_AGGREGATE = {
    "total_entries": 134,
    "eligible": 51,
    "excluded": 83,
    "probe_context_overflow_count": 2,
    "by_variant": {
        "model_1_full": {
            "eligible": 11,
            "excluded": 56,
            "min": 5486,
            "p50": 8457,
            "p90": 17114.4,
            "max": 50223,
        },
        "model_1_reduced": {
            "eligible": 40,
            "excluded": 27,
            "min": 1734,
            "p50": 5942,
            "p90": 12431,
            "max": 49772,
        },
    },
    "paired_intersection": 11,
    "reduction_coverage_gain": 29,
}


def _sha256_canonical(value: object) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def token_census_format_sha256() -> str:
    return _sha256_canonical(ReviewResult.model_json_schema())


def load_token_census(path: str | Path) -> TokenCensus:
    return TokenCensus.model_validate_json(Path(path).read_text(encoding="utf-8"))


def _percentile(values: list[int], probability: float) -> int | float:
    ordered = sorted(values)
    position = probability * (len(ordered) - 1)
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    value = ordered[lower] + (ordered[upper] - ordered[lower]) * (
        position - lower
    )
    rounded = round(value, 10)
    return int(rounded) if rounded.is_integer() else rounded


def primary_census_aggregate(
    census: TokenCensus,
    *,
    length_band_by_sample: dict[str, str],
) -> dict[str, Any]:
    """Derive the content-free primary eligibility aggregate frozen in the lock."""

    entries = [
        entry
        for entry in census.entries
        if entry.experiment == "primary_matrix"
    ]
    by_slot: dict[str, dict[str, int | float]] = {}
    for slot in ("model_1", "model_2", "model_3"):
        slot_entries = [entry for entry in entries if entry.model_slot == slot]
        tokens = [entry.prompt_tokens for entry in slot_entries]
        by_slot[slot] = {
            "eligible": sum(entry.eligible for entry in slot_entries),
            "excluded": sum(not entry.eligible for entry in slot_entries),
            "p50": _percentile(tokens, 0.5),
            "p90": _percentile(tokens, 0.9),
            "max": max(tokens),
        }
    by_condition: dict[str, dict[str, int]] = {}
    for condition in ("baseline", "few", "static"):
        condition_entries = [
            entry
            for entry in entries
            if entry.variant.endswith(f"_{condition}")
        ]
        by_condition[condition] = {
            "eligible": sum(entry.eligible for entry in condition_entries),
            "excluded": sum(not entry.eligible for entry in condition_entries),
        }
    eligible_by_variant = {
        variant: {
            entry.sample_id
            for entry in entries
            if entry.variant == variant and entry.eligible
        }
        for variant in sorted({entry.variant for entry in entries})
    }
    baseline_common = set.intersection(
        *(
            eligible_by_variant[f"model_{index}_baseline"]
            for index in range(1, 4)
        )
    )
    intersections = {"baseline_all_models": len(baseline_common)}
    for index in range(1, 4):
        baseline = eligible_by_variant[f"model_{index}_baseline"]
        intersections[f"rq2_model_{index}"] = len(
            baseline & eligible_by_variant[f"model_{index}_few"]
        )
        intersections[f"rq3_model_{index}"] = len(
            baseline & eligible_by_variant[f"model_{index}_static"]
        )
    tokens = [entry.prompt_tokens for entry in entries]
    short_samples = {
        sample_id
        for sample_id, band in length_band_by_sample.items()
        if band == "short"
    }
    return {
        "total_entries": len(entries),
        "eligible": sum(entry.eligible for entry in entries),
        "excluded": sum(not entry.eligible for entry in entries),
        "probe_context_overflow_count": sum(
            entry.probe_context_overflow for entry in entries
        ),
        "tokens": {
            "min": min(tokens),
            "p50": _percentile(tokens, 0.5),
            "p90": _percentile(tokens, 0.9),
            "max": max(tokens),
        },
        "by_slot": by_slot,
        "by_condition": by_condition,
        "eligible_by_cell": {
            variant: len(sample_ids)
            for variant, sample_ids in eligible_by_variant.items()
        },
        "common_intersections": intersections,
        "excluded_length_bands": sorted(
            {
                length_band_by_sample[entry.sample_id]
                for entry in entries
                if not entry.eligible
            }
        ),
        "short_sample_count": len(short_samples),
        "all_short_cells_eligible": all(
            entry.eligible
            for entry in entries
            if entry.sample_id in short_samples
        ),
    }


def ablation_census_aggregate(census: TokenCensus) -> dict[str, Any]:
    """Derive direct and paired context-ablation eligibility coverage."""

    entries = [
        entry
        for entry in census.entries
        if entry.experiment == "ablation_context_reduction"
    ]
    eligible_by_variant: dict[str, set[str]] = {}
    by_variant: dict[str, dict[str, int | float]] = {}
    for variant in ("model_1_full", "model_1_reduced"):
        variant_entries = [entry for entry in entries if entry.variant == variant]
        tokens = [entry.prompt_tokens for entry in variant_entries]
        eligible = {
            entry.sample_id for entry in variant_entries if entry.eligible
        }
        eligible_by_variant[variant] = eligible
        by_variant[variant] = {
            "eligible": len(eligible),
            "excluded": sum(not entry.eligible for entry in variant_entries),
            "min": min(tokens),
            "p50": _percentile(tokens, 0.5),
            "p90": _percentile(tokens, 0.9),
            "max": max(tokens),
        }
    full = eligible_by_variant["model_1_full"]
    reduced = eligible_by_variant["model_1_reduced"]
    return {
        "total_entries": len(entries),
        "eligible": sum(entry.eligible for entry in entries),
        "excluded": sum(not entry.eligible for entry in entries),
        "probe_context_overflow_count": sum(
            entry.probe_context_overflow for entry in entries
        ),
        "by_variant": by_variant,
        "paired_intersection": len(full & reduced),
        "reduction_coverage_gain": len(reduced - full),
    }


def _expected_request(
    *,
    experiment: str,
    config_sha256: str,
    variant: RunVariant,
    request: RequestSnapshot,
    prepared: PreparedReview,
    model_tag: str,
) -> dict[str, Any]:
    if not prepared.system.strip() or not prepared.user.strip():
        raise ValueError(
            f"token census request {request.request_id} has a blank rendered prompt"
        )
    system_sha256 = hashlib.sha256(prepared.system.encode("utf-8")).hexdigest()
    user_sha256 = hashlib.sha256(prepared.user.encode("utf-8")).hexdigest()
    prompt_char_count = len(prepared.system) + len(prepared.user)
    prompt_byte_count = len(prepared.system.encode("utf-8")) + len(
        prepared.user.encode("utf-8")
    )
    if (
        prepared.system_sha256 != system_sha256
        or prepared.user_sha256 != user_sha256
        or request.system_prompt_sha256 != system_sha256
        or request.user_prompt_sha256 != user_sha256
        or request.prompt_char_count != prompt_char_count
        or request.prompt_byte_count != prompt_byte_count
    ):
        raise ValueError(
            f"token census request {request.request_id} prompt identity differs "
            "from rendered content"
        )
    return {
        "experiment": experiment,
        "config_source_sha256": config_sha256,
        "request_id": request.request_id,
        "sample_id": request.sample_id,
        "variant": request.variant,
        "model_slot": variant.model_slot,
        "model_tag": model_tag,
        "system_prompt_sha256": request.system_prompt_sha256,
        "user_prompt_sha256": request.user_prompt_sha256,
        "system": prepared.system,
        "user": prepared.user,
    }


def _public_expected(value: dict[str, Any]) -> dict[str, Any]:
    return {
        key: item
        for key, item in value.items()
        if key not in {"system", "user"}
    }


def census_exclusions(
    census: TokenCensus,
    *,
    config: ExperimentConfig,
    config_source_sha256: str,
    requests: list[RequestSnapshot],
    prepared: dict[tuple[str, str], PreparedReview],
    model_tags: dict[str, str],
    primary_config_source_sha256: str | None = None,
) -> dict[tuple[str, str], str]:
    """Validate exact request identities and return direct token exclusions."""

    variant_by_name = {variant.name: variant for variant in config.variants}
    if config.name == "stability_subset":
        if primary_config_source_sha256 is None:
            raise ValueError(
                "stability census validation requires the primary config hash"
            )
        expected = {
            (request.sample_id, variant_by_name[request.variant].model_slot): (
                request,
                variant_by_name[request.variant],
            )
            for request in requests
        }
        observed = {
            (entry.sample_id, entry.model_slot): entry
            for entry in census.entries
            if entry.experiment == "primary_matrix"
            and entry.variant == f"{entry.model_slot}_baseline"
            and (entry.sample_id, entry.model_slot) in expected
        }
        if set(expected) != set(observed):
            raise ValueError(
                "stability subset differs from primary baseline census coverage"
            )
        exclusions: dict[tuple[str, str], str] = {}
        for key, (request, variant) in expected.items():
            entry = observed[key]
            if (
                entry.config_source_sha256 != primary_config_source_sha256
                or entry.model_tag != model_tags[variant.model_slot]
                or entry.system_prompt_sha256 != request.system_prompt_sha256
                or entry.user_prompt_sha256 != request.user_prompt_sha256
            ):
                raise ValueError(
                    "stability request differs from its primary baseline census"
                )
            if not entry.eligible:
                exclusions[(request.variant, request.sample_id)] = (
                    f"frozen primary-baseline token census: "
                    f"{entry.prompt_tokens} tokens exceed "
                    f"{census.input_budget_tokens} input-token budget"
                )
        return exclusions

    expected = {
        request.request_id: _expected_request(
            experiment=config.name,
            config_sha256=config_source_sha256,
            variant=variant_by_name[request.variant],
            request=request,
            prepared=prepared[(request.variant, request.sample_id)],
            model_tag=model_tags[variant_by_name[request.variant].model_slot],
        )
        for request in requests
    }
    observed = {
        entry.request_id: entry
        for entry in census.entries
        if entry.experiment == config.name
    }
    if set(expected) != set(observed):
        missing = sorted(set(expected) - set(observed))
        extra = sorted(set(observed) - set(expected))
        raise ValueError(
            f"token census request set differs for {config.name}; "
            f"missing={missing[:5]}, extra={extra[:5]}"
        )
    exclusions: dict[tuple[str, str], str] = {}
    for request_id, expected_value in expected.items():
        entry = observed[request_id]
        public_expected = _public_expected(expected_value)
        public_observed = entry.model_dump(
            mode="json",
            exclude={"prompt_tokens", "probe_context_overflow", "eligible"},
        )
        if public_observed != public_expected:
            raise ValueError(
                f"token census identity drift for {config.name}/{request_id}"
            )
        if not entry.eligible:
            exclusions[(entry.variant, entry.sample_id)] = (
                f"frozen token census: {entry.prompt_tokens} tokens exceed "
                f"{census.input_budget_tokens} input-token budget"
            )
    return exclusions


def validate_census_models(
    census: TokenCensus,
    *,
    ollama_version: str,
    models: list[ModelSnapshot],
) -> None:
    if census.ollama_version != ollama_version:
        raise ValueError("token census Ollama version differs from runtime")
    current = {
        model.slot: (
            model.resolved_tag,
            model.digest,
            model.quantization_level,
            model.model_context_length,
        )
        for model in models
    }
    frozen = {
        model.slot: (
            model.tag,
            model.digest,
            model.quantization,
            model.advertised_context_length,
        )
        for model in census.models
        if model.slot in current
    }
    if current != frozen:
        raise ValueError("token census models differ from current runtime")
