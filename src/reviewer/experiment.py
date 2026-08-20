"""Batch experiment runner: samples x frozen variants x repetitions -> CSV."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import yaml

from .config import ExperimentConfig
from .dataset import load_samples
from .evaluation import evaluate_run
from .ollama_client import OllamaClient
from .reviewer import run_review


CSV_COLUMNS = [
    "config_version",
    "experiment",
    "research_question",
    "variant",
    "model",
    "model_digest",
    "preprocess",
    "prompt",
    "prompt_version",
    "evaluator_version",
    "temperature",
    "seed",
    "repetition",
    "sample_id",
    "sample_scope",
    "json_valid",
    "schema_valid",
    "match_final",
    "ambiguous_candidate_pairs",
    "tp",
    "fp",
    "fn",
    "precision",
    "recall",
    "f1",
    "severity_accuracy",
    "localization_accuracy",
    "latency_s",
    "prompt_tokens",
    "completion_tokens",
    "completion_tokens_per_second",
    "n_pred",
    "n_quality_findings",
    "n_reference",
    "verified_clean_control",
    "error",
]


def run_experiment(config_path: str) -> Path:
    config = ExperimentConfig.model_validate(
        yaml.safe_load(Path(config_path).read_text(encoding="utf-8"))
    )
    samples = load_samples(
        config.samples_path,
        config.references_path,
        scopes=config.evaluation_scopes,
    )
    if not samples:
        raise RuntimeError("No eligible samples with matching frozen references found")

    client = OllamaClient()
    output = Path(config.output_csv)
    prediction_output = Path(config.output_jsonl)
    output.parent.mkdir(parents=True, exist_ok=True)
    prediction_output.parent.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, object]] = []
    prediction_records: list[dict[str, object]] = []
    total = len(samples) * len(config.variants) * config.repetitions
    run_number = 0

    for variant in config.variants:
        model_digest = client.ensure_model(variant.model)
        for sample in samples:
            for repetition in range(1, config.repetitions + 1):
                run_number += 1
                print(
                    f"[{run_number}/{total}] {variant.name} :: "
                    f"{sample.sample_id} :: repeat {repetition}"
                )
                run = run_review(
                    code=sample.code,
                    model=variant.model,
                    preprocess=variant.preprocess,
                    prompt=variant.prompt,
                    temperature=variant.temperature,
                    seed=variant.seed,
                    client=client,
                )
                reference_count = len(sample.reference.accepted_primary_issues)
                if run.is_valid:
                    assert run.result is not None
                    match = evaluate_run(
                        run.result,
                        sample.reference,
                        source_code=sample.code,
                    )
                    ambiguous_pairs = [
                        {
                            "prediction_id": pair.prediction_id,
                            "reference_issue_id": pair.reference_issue_id,
                            "line_overlap": pair.line_overlap,
                            "symbol_match": pair.symbol_match,
                            "symbol_conflict": pair.symbol_conflict,
                        }
                        for pair in match.ambiguous_pairs
                    ]
                    metrics: dict[str, object] = {
                        "match_final": match.is_final,
                        "ambiguous_candidate_pairs": len(match.ambiguous_pairs),
                        "tp": match.tp,
                        "fp": match.fp,
                        "fn": match.fn,
                        "precision": match.precision,
                        "recall": match.recall,
                        "f1": match.f1,
                        "severity_accuracy": match.severity_accuracy,
                        "localization_accuracy": match.localization_accuracy,
                        "n_pred": len(run.result.issues),
                        "n_quality_findings": len(run.result.quality_findings),
                    }
                else:
                    ambiguous_pairs = []
                    metrics = {
                        "match_final": False,
                        "ambiguous_candidate_pairs": 0,
                        "tp": 0,
                        "fp": 0,
                        "fn": reference_count,
                        "precision": 0.0,
                        "recall": 0.0,
                        "f1": 0.0,
                        "severity_accuracy": 0.0,
                        "localization_accuracy": 0.0,
                        "n_pred": 0,
                        "n_quality_findings": 0,
                    }
                metrics.update(
                    {
                        "config_version": config.schema_version,
                        "experiment": config.name,
                        "research_question": config.research_question,
                        "variant": variant.name,
                        "model": variant.model,
                        "model_digest": model_digest or "",
                        "preprocess": variant.preprocess,
                        "prompt": variant.prompt,
                        "prompt_version": config.prompt_version,
                        "evaluator_version": config.evaluator_version,
                        "temperature": variant.temperature,
                        "seed": variant.seed,
                        "repetition": repetition,
                        "sample_id": sample.sample_id,
                        "sample_scope": sample.reference.eligibility.scope.value,
                        "json_valid": run.json_valid,
                        "schema_valid": run.schema_valid,
                        "latency_s": run.latency_s,
                        "prompt_tokens": run.prompt_tokens,
                        "completion_tokens": run.completion_tokens,
                        "completion_tokens_per_second": (
                            run.completion_tokens_per_second or ""
                        ),
                        "n_reference": reference_count,
                        "verified_clean_control": (
                            sample.reference.clean_status.value == "verified_clean"
                        ),
                        "error": run.error or "",
                    }
                )
                rows.append(metrics)
                prediction_records.append(
                    {
                        "config_version": config.schema_version,
                        "experiment": config.name,
                        "variant": variant.name,
                        "model": variant.model,
                        "model_digest": model_digest,
                        "repetition": repetition,
                        "sample_id": sample.sample_id,
                        "json_valid": run.json_valid,
                        "schema_valid": run.schema_valid,
                        "raw_output": run.raw_output,
                        "prediction": (
                            run.result.model_dump(mode="json")
                            if run.result is not None
                            else None
                        ),
                        "ambiguous_candidate_pairs": ambiguous_pairs,
                        "error": run.error,
                    }
                )

    with output.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    with prediction_output.open("w", encoding="utf-8", newline="\n") as stream:
        for record in prediction_records:
            stream.write(
                json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"
            )
    print(f"\nWrote {output}")
    print(f"Wrote {prediction_output}")
    return output
