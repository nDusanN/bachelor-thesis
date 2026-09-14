# Local LLM Python Code Reviewer Benchmark

This repository contains the code and data used to evaluate local Ollama models
as reviewers of Python programs. The benchmark compares three model slots,
zero-shot and few-shot prompting, and raw versus static-analysis context.

## Goal

The project measures whether a model finds objectively verifiable correctness,
runtime, performance, and security defects. The main outcomes are precision,
recall, and F1 at issue level. It also records severity agreement, localization,
latency, output validity, and repeatability.

## Repository structure

| Path | Contents |
|---|---|
| `src/reviewer/` | Dataset loading, prompting, Ollama client, experiment runner, evaluation, and analysis |
| `data/` | Canonical 200-program benchmark and 15-program calibration set |
| `experiments/` | Experiment configurations, analysis views, and the versioned lock |
| `prompts/` | Evaluation prompt and calibration metadata |
| `schemas/` | Generated JSON Schema contracts |
| `scripts/` | Dataset, schema, lock, and token-census utilities |
| `tests/` | Automated tests |
| `examples/` | Three small programs for smoke testing |

The data layout and record counts are described in
[`data/README.md`](data/README.md).

## Installation

Python 3.12 and a local [Ollama](https://ollama.com/) installation are
recommended.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

Set `OLLAMA_MODEL_1`, `OLLAMA_MODEL_2`, and `OLLAMA_MODEL_3` in `.env` to exact
installed model tags. The default Ollama endpoint is
`http://localhost:11434`.

## Quick start

Review one Python file:

```bash
python cli.py review examples/python-samples/factorial_buggy.py \
  --model qwen2.5-coder:7b
```

Validate the public smoke configuration without contacting Ollama:

```bash
python cli.py run experiments/configs/smoke.yaml --dry-run
```

Run the smoke experiment after configuring the three model tags:

```bash
python cli.py run experiments/configs/smoke.yaml
```

## Experiments

`experiments/configs/primary_matrix.yaml` defines the main nine-condition
matrix: three models, each evaluated with a raw zero-shot baseline, a raw
few-shot prompt, and static-analysis context. Additional configurations cover
repeatability, context reduction, and hardware timing.

The benchmark uses `data/rawSamples.jsonl` and the final reference in
`data/phase-3-adjudication/reference.jsonl`. The calibration programs under
`data/calibration/` were used to refine the annotation process and are excluded
from benchmark scoring.

Before a measured run, verify the experiment lock:

```bash
python scripts/experiment_lock.py verify --allow-unresolved
```

The lock remains a template until exact model and runtime values and the token
census are recorded.

## Tests

```bash
python scripts/export_schemas.py --check
python -m pytest -q
python -m compileall -q src cli.py scripts tests
```

Generated experiment inputs and run outputs are written under
`experiments/inputs/` and `experiments/results/`; both are excluded from Git.
