# Experiment operator guide

Run all commands from the repository root. The runner reads restricted local
artifacts but never modifies them, never sends them outside the configured local
Ollama host, and never pulls models.

## 1. Install and verify the platform

```bash
python -m pip install -r requirements.txt
python scripts/export_schemas.py --check
python scripts/experiment_lock.py verify --allow-unresolved
python -m pytest -q
python -m compileall -q src cli.py scripts tests
python cli.py run experiments/configs/smoke.yaml --dry-run
```

The last command validates the public fixture, prompt rendering, model-slot
placeholders, context policy, and counterbalanced schedule without Ollama.

## 2. Freeze local model inputs

Choose three exact tags that fit the target machine; do not use mutable shorthand
or inferred defaults. Record them in the ignored `.env`:

```bash
cp .env.example .env
# Edit .env:
# OLLAMA_MODEL_1=<exact-installed-tag>
# OLLAMA_MODEL_2=<exact-installed-tag>
# OLLAMA_MODEL_3=<exact-installed-tag>
```

Online preflight verifies exact tag presence, model metadata/digest, advertised
context length, Ollama version, Python/package versions, CPU, memory, and
accelerator metadata:

```bash
python cli.py preflight experiments/configs/smoke.yaml \
  --output experiments/results/smoke-preflight.json
```

A final scientific run requires a clean tracked worktree. `--allow-dirty` exists
only for local diagnostics and is recorded in the manifest.

Before choosing the final machine, follow the matched short/medium/long
[hardware and Azure runbook](hardware-and-azure-runbook.md). The work PC,
development Mac and Azure runs are capacity checks only; all final paired cells
must execute on one frozen hardware/software environment.

## 3. Run smoke and estimate the matrix

The smoke config performs one excluded warm-up and three measured public samples
per model slot:

```bash
python cli.py run experiments/configs/smoke.yaml
```

After the private benchmark, frozen references, and calibration exemplars are
present, extrapolate from measured smoke latency:

```bash
python cli.py estimate \
  experiments/results/smoke_three_models \
  experiments/configs/rq1_model_comparison.yaml \
  experiments/configs/rq2_zero_vs_few.yaml \
  experiments/configs/rq3_raw_vs_static.yaml \
  experiments/configs/stability_subset.yaml \
  experiments/configs/ablation_context_reduction.yaml \
  --hourly-rate-usd 0.658 \
  --output experiments/results/execution-estimate.json
```

The estimate uses measured p50/p90 latency by model slot. Use p90 for time and
cost planning; it is an empirical planning quantile, not a confidence interval.

## 4. Preflight frozen private inputs

Place the separately finalized artifacts at:

```text
data/dataset/raw/samples.jsonl
data/dataset/adjudicated/reference-v1.jsonl
data/dataset/calibration/samples.jsonl
data/dataset/calibration/few_shot_examples.jsonl
```

Before any scored inference, complete the Serbian
[experiment-freeze checklist](checklista-zamrzavanja-eksperimenta.md).
`experiments/experiment-lock-v1.json` currently contains explicit unresolved
private/model/runtime placeholders. Offline preflight verifies every already
locked tracked hash; online scored preflight refuses until the lock is finalized,
committed, clean, and identical to the chosen machine.

Validate every primary config without Ollama:

```bash
python cli.py run experiments/configs/rq1_model_comparison.yaml --dry-run
python cli.py run experiments/configs/rq2_zero_vs_few.yaml --dry-run
python cli.py run experiments/configs/rq3_raw_vs_static.yaml --dry-run
python cli.py run experiments/configs/stability_subset.yaml --dry-run
python cli.py run experiments/configs/ablation_context_reduction.yaml --dry-run
```

Preflight fails if a sample/reference is missing, a hash or schema differs, code
is duplicated or invalid, scopes are empty, few-shot exemplars are not from the
15-program calibration pool, or calibration overlaps the scored benchmark.
Context overflow is explicit. If one side of a planned comparison overflows,
that sample is excluded from every paired variant rather than silently creating
unequal samples.

Run online preflight immediately before each experiment to freeze hardware and
model metadata:

```bash
python cli.py preflight experiments/configs/rq1_model_comparison.yaml \
  --output experiments/results/rq1-preflight.json
```

Keep preflight reports outside the configured run directory, which must be empty
for a new immutable run.

## 5. Execute, resume, and inspect

```bash
python cli.py run experiments/configs/rq1_model_comparison.yaml
```

Each configured run directory contains:

```text
manifest.json          # immutable, read-only provenance and complete schedule
records/TASK-*.json    # atomic source of truth: raw + parsed + evaluation
records.jsonl          # atomically rebuilt convenience checkpoint
metrics.csv            # atomically rebuilt convenience projection
progress.json          # mutable checkpoint status
summary.json           # completion state; final_metrics_ready gates reporting
failed_attempts/       # preserved operator-approved retry history
```

After interruption, resume only the same config/data/code/models:

```bash
python cli.py run experiments/configs/rq1_model_comparison.yaml --resume
```

Transport retries happen automatically within the configured per-sample total
timeout. JSON/schema/context/evaluation failures are never retried
automatically. Inspect the preserved task record first; only then authorize a
new preserved attempt:

```bash
python cli.py run experiments/configs/rq1_model_comparison.yaml \
  --resume --retry-failed
```

## 6. Produce final analysis

```bash
python cli.py analyze experiments/results/rq1_model_comparison \
  --output experiments/results/rq1-analysis.json
```

Analysis refuses incomplete runs, failed tasks, or unresolved ambiguous
candidate pairs. For ambiguous pairs, create ignored JSONL records with the
following strict shape, using the manifest/task/pair IDs already persisted in
`records/TASK-*.json`:

```json
{"schema_version":"match-adjudication-v1.0.0","manifest_id":"RUN-...","task_id":"TASK-...","prediction_id":"PRED-001","reference_issue_id":"sample:PRI-001","same_issue":true,"adjudicator":"author","rationale":"Code-grounded semantic rationale.","decided_at":"2026-08-30T15:00:00+02:00"}
```

Then rerun analysis without changing immutable raw records:

```bash
python cli.py analyze experiments/results/rq1_model_comparison \
  --adjudications experiments/results/rq1-match-adjudications.jsonl \
  --output experiments/results/rq1-analysis.json
```

Analysis validates every decision against the deterministic candidate set and
records the adjudication file hash. It reports micro/macro issue metrics with
bootstrap intervals and planned paired
contrasts with 10,000 seeded bootstrap resamples, two-sided Wilcoxon signed-rank
tests, Holm family-wise correction, and matched-pairs rank-biserial effect size.

Repeat for RQ2 and RQ3. The stability config uses three repetitions on a
deterministically selected 20-sample operational subset; it does not multiply
the full research matrix.
