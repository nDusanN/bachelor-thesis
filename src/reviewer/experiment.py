"""Batch experiment runner: (samples × variants) -> CSV."""
from __future__ import annotations
import csv
from pathlib import Path
from typing import List
import yaml
from .config import ExperimentConfig
from .dataset import load_samples
from .reviewer import run_review
from .evaluation import evaluate_run
from .ollama_client import OllamaClient


CSV_COLUMNS = [
    "experiment", "variant", "model", "preprocess", "prompt",
    "sample_id", "valid_json", "tp", "fp", "fn",
    "precision", "recall", "f1",
    "severity_accuracy",
    "latency_s", "prompt_tokens", "completion_tokens",
    "n_pred", "n_gt", "error",
]


def run_experiment(config_path: str) -> Path:
    cfg = ExperimentConfig.model_validate(yaml.safe_load(Path(config_path).read_text()))
    samples = load_samples(cfg.samples_dir, cfg.ground_truth_dir)
    if not samples:
        raise RuntimeError("No samples found.")
    client = OllamaClient()
    out = Path(cfg.output_csv)
    out.parent.mkdir(parents=True, exist_ok=True)

    rows: List[dict] = []
    total = len(samples) * len(cfg.variants)
    i = 0
    for variant in cfg.variants:
        client.ensure_model(variant.model)
        for sample in samples:
            i += 1
            print(f"[{i}/{total}] {variant.name} :: {sample.sample_id}")
            run = run_review(
                code=sample.code, model=variant.model,
                preprocess=variant.preprocess, prompt=variant.prompt,
                temperature=variant.temperature, client=client,
            )
            if run.valid_json and run.result is not None:
                m = evaluate_run(run.result, sample.ground_truth)
                row = dict(
                    valid_json=True, tp=m.tp, fp=m.fp, fn=m.fn,
                    precision=m.precision, recall=m.recall, f1=m.f1,
                    severity_accuracy=m.severity_accuracy,
                    n_pred=len(run.result.issues),
                )
            else:
                row = dict(
                    valid_json=False, tp=0, fp=0, fn=len(sample.ground_truth.issues),
                    precision=0.0, recall=0.0, f1=0.0, severity_accuracy=0.0,
                    n_pred=0,
                )
            row.update(dict(
                experiment=cfg.name, variant=variant.name, model=variant.model,
                preprocess=variant.preprocess, prompt=variant.prompt,
                sample_id=sample.sample_id,
                latency_s=run.latency_s,
                prompt_tokens=run.prompt_tokens,
                completion_tokens=run.completion_tokens,
                n_gt=len(sample.ground_truth.issues),
                error=run.error or "",
            ))
            rows.append(row)

    with out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        w.writeheader()
        w.writerows(rows)
    print(f"\nWrote {out}")
    return out
