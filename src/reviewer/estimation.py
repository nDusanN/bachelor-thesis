"""Estimate full-run wall time from completed measured smoke calls."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from statistics import median

from .artifacts import RunArtifactStore
from .config import MODEL_PLACEHOLDER
from .preflight import preflight_experiment


def _percentile(values: list[float], probability: float) -> float:
    ordered = sorted(values)
    position = probability * (len(ordered) - 1)
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower
    return ordered[lower] * (1 - fraction) + ordered[upper] * fraction


def estimate_execution_time(
    smoke_run_dir: str | Path,
    config_paths: list[str | Path],
    *,
    hourly_rate_usd: float | None = None,
) -> dict[str, object]:
    if hourly_rate_usd is not None and hourly_rate_usd <= 0:
        raise ValueError("hourly_rate_usd must be positive")
    store = RunArtifactStore(smoke_run_dir)
    manifest = store.load_manifest()
    records = store.ordered_records(manifest)
    latencies: dict[str, list[float]] = {}
    placement: dict[str, Counter[str]] = {}
    vram_fractions: dict[str, list[float]] = {}
    for record in records:
        if (
            record.status in {"completed", "diagnostic"}
            and record.task.kind == "measured"
            and record.response is not None
        ):
            slot = record.task.model_slot
            latencies.setdefault(slot, []).append(record.response.latency_s)
            if record.response.runtime_processor is not None:
                placement.setdefault(slot, Counter())[
                    record.response.runtime_processor
                ] += 1
            if record.response.model_vram_fraction is not None:
                vram_fractions.setdefault(slot, []).append(
                    record.response.model_vram_fraction
                )
    if not latencies:
        raise ValueError("smoke run has no completed measured latency records")
    latency_stats = {
        slot: {
            "sample_count": len(values),
            "retried_success_count": sum(
                record.response is not None
                and record.response.attempts > 1
                for record in records
                if record.status in {"completed", "diagnostic"}
                and record.task.kind == "measured"
                and record.task.model_slot == slot
            ),
            "p50_s": median(values),
            "p90_s": _percentile(values, 0.9),
        }
        for slot, values in latencies.items()
    }

    smoke_decoding = manifest.config["decoding"]
    smoke_warmups = manifest.config["execution"]["warmup_runs"]
    smoke_models = {model.slot: model.resolved_tag for model in manifest.models}
    estimates: list[dict[str, object]] = []
    total_p50_seconds = 0.0
    total_p90_seconds = 0.0
    for config_path in config_paths:
        preflight = preflight_experiment(config_path, online=False)
        if preflight.config.decoding.model_dump(mode="json") != smoke_decoding:
            raise ValueError(
                f"{preflight.config.name} decoding settings differ from the smoke run"
            )
        if preflight.config.execution.warmup_runs != smoke_warmups:
            raise ValueError(
                f"{preflight.config.name} warm-up count differs from the smoke run"
            )
        for slot, tag in preflight.model_tags.items():
            if MODEL_PLACEHOLDER.fullmatch(tag) is None and tag != smoke_models[slot]:
                raise ValueError(
                    f"{preflight.config.name} resolves {slot} to {tag!r}, "
                    f"but smoke used {smoke_models[slot]!r}"
                )

        task_counts: dict[str, int] = {}
        for task in preflight.schedule:
            if not task.excluded:
                task_counts[task.model_slot] = task_counts.get(task.model_slot, 0) + 1
        missing = sorted(set(task_counts) - set(latency_stats))
        if missing:
            raise ValueError(
                "smoke run lacks measured latency for model slots: "
                + ", ".join(missing)
            )
        p50_seconds = sum(
            task_counts[slot] * latency_stats[slot]["p50_s"] for slot in task_counts
        )
        p90_seconds = sum(
            task_counts[slot] * latency_stats[slot]["p90_s"] for slot in task_counts
        )
        total_p50_seconds += p50_seconds
        total_p90_seconds += p90_seconds
        estimates.append(
            {
                "config": str(config_path),
                "experiment": preflight.config.name,
                "unique_condition_count": len(
                    {
                        (
                            variant.model_slot,
                            variant.preprocess,
                            variant.prompt,
                        )
                        for variant in preflight.config.variants
                    }
                ),
                "scheduled_nonexcluded_calls": sum(task_counts.values()),
                "calls_by_model_slot": task_counts,
                "estimated_p50_seconds": p50_seconds,
                "estimated_p50_hours": p50_seconds / 3600,
                "estimated_p90_seconds": p90_seconds,
                "estimated_p90_hours": p90_seconds / 3600,
                "estimated_p50_compute_cost_usd": (
                    p50_seconds / 3600 * hourly_rate_usd
                    if hourly_rate_usd is not None
                    else None
                ),
                "estimated_p90_compute_cost_usd": (
                    p90_seconds / 3600 * hourly_rate_usd
                    if hourly_rate_usd is not None
                    else None
                ),
            }
        )
    return {
        "smoke_manifest_id": manifest.manifest_id,
        "conditions": {
            "selected_samples": [
                {
                    "sample_id": sample.sample_id,
                    "code_sha256": sample.code_sha256,
                    "length_band": sample.length_band,
                }
                for sample in manifest.dataset.samples
                if sample.selected
            ],
            "models": [model.model_dump(mode="json") for model in manifest.models],
            "decoding": smoke_decoding,
            "warmup_runs": smoke_warmups,
        },
        "measured_latency_by_model_slot": latency_stats,
        "runtime_placement_by_model_slot": {
            slot: {
                "processor_counts": dict(placement.get(slot, Counter())),
                "p50_model_vram_fraction": (
                    median(vram_fractions[slot]) if slot in vram_fractions else None
                ),
            }
            for slot in latency_stats
        },
        "experiments": estimates,
        "total_estimated_p50_seconds": total_p50_seconds,
        "total_estimated_p50_hours": total_p50_seconds / 3600,
        "total_estimated_p90_seconds": total_p90_seconds,
        "total_estimated_p90_hours": total_p90_seconds / 3600,
        "hourly_rate_usd": hourly_rate_usd,
        "total_estimated_p50_compute_cost_usd": (
            total_p50_seconds / 3600 * hourly_rate_usd
            if hourly_rate_usd is not None
            else None
        ),
        "total_estimated_p90_compute_cost_usd": (
            total_p90_seconds / 3600 * hourly_rate_usd
            if hourly_rate_usd is not None
            else None
        ),
        "assumption": (
            "Linear extrapolation from measured per-slot p50/p90 smoke latency "
            "under identical model, decoding, context, output-cap, and warm-up "
            "conditions. Use the p90 estimate for budget/runtime planning."
            " Compute-only cost excludes disks, IPs, egress, tax, and price changes."
        ),
    }
