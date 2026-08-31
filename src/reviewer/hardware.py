"""Validate matched hardware smoke runs and report feasibility without ranking."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from statistics import median

from .artifacts import RunArtifactStore


def _percentile(values: list[float], probability: float) -> float:
    ordered = sorted(values)
    position = probability * (len(ordered) - 1)
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower
    return ordered[lower] * (1 - fraction) + ordered[upper] * fraction


def _condition_fingerprint(manifest) -> dict[str, object]:
    return {
        "git": manifest.git.model_dump(mode="json"),
        "samples": [
            (
                sample.sample_id,
                sample.code_sha256,
                sample.reference_sha256,
                sample.length_band,
            )
            for sample in manifest.dataset.samples
            if sample.selected
        ],
        "models": [
            (
                model.slot,
                model.resolved_tag,
                model.digest,
                model.quantization_level,
            )
            for model in manifest.models
        ],
        "software": {
            "python_version": manifest.runtime.python_version,
            "python_implementation": manifest.runtime.python_implementation,
            "ollama_version": manifest.runtime.ollama_version,
            "package_versions": manifest.runtime.package_versions,
        },
        "contracts": manifest.contracts.model_dump(mode="json"),
        "variants": manifest.config["variants"],
        "decoding": manifest.config["decoding"],
        "context": manifest.config["context"],
        "warmup_runs": manifest.config["execution"]["warmup_runs"],
        "diagnostic_context_overflow_bands": manifest.config[
            "diagnostic_context_overflow_bands"
        ],
        "schedule_sha256": manifest.schedule_sha256,
    }


def validate_hardware_smoke_run(
    manifest,
    records,
) -> list[dict[str, object]]:
    """Require short/medium full-GPU success and type expected long overflow."""

    band_by_sample = {
        sample.sample_id: sample.length_band
        for sample in manifest.dataset.samples
        if sample.selected
    }
    expected_overflow_bands = set(
        manifest.config.get("diagnostic_context_overflow_bands", [])
    )
    operational_findings: list[dict[str, object]] = []
    successful_bands: dict[str, set[str]] = {}
    for record in records:
        if record.task.kind != "measured":
            if (
                record.status != "warmup"
                or record.response is None
                or record.response.runtime_processor != "gpu"
            ):
                raise ValueError(
                    "hardware smoke warmups require successful full-GPU placement"
                )
            continue
        if record.status == "excluded":
            continue
        band = band_by_sample[record.task.sample_id]
        if record.status == "capacity_overflow":
            if (
                band not in expected_overflow_bands
                or record.response is None
                or record.response.capacity_prompt_tokens is None
                or record.response.capacity_effective_limit is None
                or record.response.capacity_limit_source is None
            ):
                raise ValueError(
                    "hardware smoke contains an unexpected context overflow"
                )
            operational_findings.append(
                {
                    "finding_type": "capacity_overflow",
                    "model_slot": record.task.model_slot,
                    "sample_id": record.task.sample_id,
                    "length_band": band,
                    "prompt_tokens": (
                        record.response.capacity_prompt_tokens
                    ),
                    "effective_limit": (
                        record.response.capacity_effective_limit
                    ),
                    "limit_source": record.response.capacity_limit_source,
                }
            )
            continue
        if record.status == "diagnostic_failure":
            if record.response is None or record.response.runtime_processor != "gpu":
                raise ValueError(
                    "hardware diagnostic failure lacks full-GPU placement"
                )
            operational_findings.append(
                {
                    "finding_type": "diagnostic_failure",
                    "model_slot": record.task.model_slot,
                    "sample_id": record.task.sample_id,
                    "length_band": band,
                    "failure_type": record.failure_type,
                    "prompt_tokens": record.response.prompt_tokens,
                    "completion_tokens": record.response.completion_tokens,
                    "latency_s": record.response.latency_s,
                }
            )
            successful_bands.setdefault(record.task.model_slot, set()).add(band)
            continue
        if record.status != "diagnostic" or record.response is None:
            raise ValueError("hardware smoke contains an invalid measured record")
        if record.response.runtime_processor != "gpu":
            raise ValueError(
                "hardware smoke successful probes require full GPU placement"
            )
        successful_bands.setdefault(record.task.model_slot, set()).add(band)
    required = {"short", "medium"}
    for slot in ("model_1", "model_2", "model_3"):
        if not required <= successful_bands.get(slot, set()):
            raise ValueError(
                f"hardware smoke {slot} lacks successful short/medium probes"
            )
    return operational_findings


def hardware_feasibility_report(run_dirs: list[str | Path]) -> dict[str, object]:
    if len(run_dirs) < 2:
        raise ValueError("at least two matched hardware runs are required")
    runs = []
    baseline = None
    for run_dir in run_dirs:
        store = RunArtifactStore(run_dir)
        manifest = store.load_manifest()
        if any(
            model.digest is None or model.quantization_level is None
            for model in manifest.models
        ):
            raise ValueError(
                f"{run_dir}: every compared model needs an exposed digest and "
                "quantization level"
            )
        records = store.ordered_records(manifest)
        if len(records) != len(manifest.schedule):
            raise ValueError(f"{run_dir}: hardware benchmark is incomplete")
        if any(record.status == "failed" for record in records):
            raise ValueError(f"{run_dir}: hardware benchmark contains failures")
        operational_findings = (
            validate_hardware_smoke_run(manifest, records)
            if not manifest.config["score_predictions"]
            else []
        )
        fingerprint = _condition_fingerprint(manifest)
        if baseline is None:
            baseline = fingerprint
        elif fingerprint != baseline:
            raise ValueError(
                f"{run_dir}: model/data/decoding/context/warm-up conditions "
                "do not match the first hardware run"
            )

        per_slot: dict[str, list] = {}
        for record in records:
            if (
                record.status in {"completed", "diagnostic", "diagnostic_failure"}
                and record.response is not None
            ):
                per_slot.setdefault(record.task.model_slot, []).append(record.response)
        slots: dict[str, object] = {}
        for slot, responses in sorted(per_slot.items()):
            latencies = [response.latency_s for response in responses]
            processors = Counter(
                response.runtime_processor or "placement_unavailable"
                for response in responses
            )
            fractions = [
                response.model_vram_fraction
                for response in responses
                if response.model_vram_fraction is not None
            ]
            slots[slot] = {
                "measured_samples": len(responses),
                "latency_p50_s_diagnostic_only": median(latencies),
                "latency_p90_s_diagnostic_only": _percentile(latencies, 0.9),
                "processor_counts": dict(processors),
                "model_vram_fraction_p50": median(fractions) if fractions else None,
                "placement_errors": sorted(
                    {
                        response.placement_error
                        for response in responses
                        if response.placement_error is not None
                    }
                ),
            }
        runs.append(
            {
                "run_dir": str(run_dir),
                "manifest_id": manifest.manifest_id,
                "runtime": manifest.runtime.model_dump(mode="json"),
                "models": [model.model_dump(mode="json") for model in manifest.models],
                "model_slot_diagnostics": slots,
                "operational_findings": operational_findings,
            }
        )
    return {
        "conditions_match": True,
        "fixed_conditions": baseline,
        "runs": runs,
        "interpretation": (
            "This is a feasibility/capacity report. Do not rank models or report "
            "cross-hardware latency differences as experimental effects. All "
            "final paired conditions must run on one fixed VM SKU, driver, "
            "Ollama version, model digest, and quantization."
        ),
    }
