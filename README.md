# Local LLM Python Code Reviewer Benchmark

Bachelor's-thesis platform for evaluating three local Ollama model slots as
reviewers of Python student programs. The repository contains the versioned
runner, frozen scientific contracts, public smoke fixtures, experiment matrix,
and analysis utilities. It does **not** contain restricted student code or
private annotations.

## Repository map

The repository is organized around the evaluation workflow and its public data:

| Path | Boundary and purpose |
|---|---|
| `src/` | Authoritative Python research backend |
| `tests/` | Backend contract and reproducibility tests |
| `scripts/` | Dataset, schema, experiment-lock, and remote-operation tools |
| `experiments/` | Frozen configurations, analysis plan, lock, and ignored results boundary |
| `prompts/` | Versioned research prompts and public provenance metadata |
| `schemas/` | Generated public data contracts |
| `examples/` | Public synthetic programs, annotations, and prediction examples |
| `data/` | Approved canonical benchmark and calibration artifacts |
| `notebooks/` | Non-authoritative exploratory analysis |

Each top-level directory has a README describing its contents.

## Frozen research design

| Question | Analysis view | Fixed controls |
|---|---:|---|
| RQ1: model comparison | 3 shared baselines | raw input, zero-shot |
| RQ2: prompting | 3 baseline/few-shot pairs | same model and common eligible subset |
| RQ3: static context | 3 baseline/static pairs | same model and common eligible subset |
| Focused ablation | 2 | raw vs coordinate-preserving reduction on `model_1` only |

`primary_matrix.yaml` physically acquires only nine unique conditions:
three models × `[raw-zero baseline, raw-few, static-zero]`. Each raw-zero
baseline is run once and reused by all three RQ views; no duplicate baseline
inference is scheduled. The committed configs use `${OLLAMA_MODEL_1}`,
`${OLLAMA_MODEL_2}`, and `${OLLAMA_MODEL_3}`. Intended candidates are
`qwen2.5-coder:7b` (anchor), `codellama:7b-instruct`, and `llama3.1:8b`, while
exact installed tags/digests remain unresolved until preflight.

Primary outcomes are issue-level micro/macro precision, recall, and F1.
Secondary outcomes are exact severity agreement, exact localization, and
verified-clean false-positive rate. Operational outcomes include JSON/schema
validity, latency, token throughput, issue-count variation, and structured
prediction repeatability.

## Safety and reproducibility

Every real run:

- validates one-to-one dataset/reference coverage, hashes, scopes, syntax, and
  calibration/benchmark disjointness before Ollama is contacted;
- sends every chat with top-level `truncate=false`; a nested Ollama context
  rejection is structured and never silently retried or converted to success;
- freezes a content-free, model-specific token census (request identities and
  prompt hashes/counts/eligibility only) and excludes requests above the fixed
  6,656-token input budget before scored scheduling;
- requires exact installed model tags and never pulls a model;
- creates a read-only `manifest.json` with Git, model digest (when exposed),
  prompt/schema/preprocessor versions, decoding settings, data hashes, hardware,
  runtime versions, timestamps, and the deterministic schedule;
- writes each raw response and parsed prediction to an atomic per-task JSON
  record before rebuilding convenience JSONL/CSV checkpoints;
- excludes warm-ups from metrics, supports deterministic repetitions and
  counterbalanced order, and resumes only against an identical manifest;
- retries only configured transient transport/server failures; with the frozen
  unattended policy, persists expected JSON/schema/transport/task failures and
  continues later independent tasks without scoring a failed record as success;
- aborts on manifest/hash/storage/configuration or runtime-invariant corruption,
  keeps summaries non-final while failures exist, and retries failed records
  only after explicit `--resume --retry-failed`.

No invalid response is converted into an empty successful prediction.

## Development check

```bash
python -m pip install -r requirements.txt
python scripts/export_schemas.py --check
python scripts/experiment_lock.py verify --allow-unresolved
python -m pytest -q tests
python -m compileall -q src cli.py scripts tests
```

## Canonical result analysis

The canonical replacement-GPU acquisition is `final-20260831-r2`; the immutable
old-GPU `final-20260831` attempt is rejected by the verifier. With the fetched
tree installed under the ignored results directory:

```bash
python cli.py verify-results \
  experiments/results/runpod-return/final-20260831-r2 \
  --expected-run-id final-20260831-r2 \
  --expected-sha256sums-sha256 e58e583be80ef355e45848144e510868a68d83de216da3e48361bc9c7928e114

python cli.py prepare-adjudications \
  experiments/results/runpod-return/final-20260831-r2 \
  --expected-run-id final-20260831-r2 \
  --output experiments/results/analysis/final-20260831-r2/ambiguities.json

python cli.py analyze-results \
  experiments/results/runpod-return/final-20260831-r2 \
  --expected-run-id final-20260831-r2 \
  --adjudications-dir experiments/results/analysis/final-20260831-r2/adjudications \
  --output experiments/results/analysis/final-20260831-r2/analysis.json

python cli.py generate-publication \
  experiments/results/analysis/final-20260831-r2/analysis.json \
  --output-dir /private/output/directory
```

The post-acquisition analysis never rewrites sealed records. It reports valid
output quality separately from a failure-penalized end-to-end view and labels
the departure from the frozen zero-failure final-analysis gate. Public
publication output is allowlisted aggregate data and rejects private sample,
task, prediction, and reference-issue identifiers.

`verify --allow-unresolved` accepts exactly fourteen remaining placeholders:
three model slots × tag/digest/quantization/advertised context, plus
`lock.environment.runtime` and the pre-freeze token-census SHA-256. Every
original dataset input is already resolved by
`python scripts/experiment_lock.py resolve-inputs`.

Offline validation of the public three-sample fixture in `examples/` does not
require Ollama:

```bash
python cli.py run experiments/configs/smoke.yaml --dry-run
```

Once exact local tags are selected, set them in `.env`, run online preflight,
then execute the measured smoke:

```bash
cp .env.example .env
# Set OLLAMA_MODEL_1, OLLAMA_MODEL_2, and OLLAMA_MODEL_3 to exact installed tags.
python cli.py preflight experiments/configs/smoke.yaml \
  --output experiments/results/smoke-preflight.json
python cli.py run experiments/configs/smoke.yaml
```

## Public canonical data

The approved canonical package is organized under [`data/`](data/README.md).
It contains the 200-program benchmark, the 15-program calibration pilot, three
merged annotation phases, the final 200-record reference, prompts, schemas,
summaries, and a SHA-256 manifest. No 25-record batch artifact is included.

Generated experiment inputs and outputs remain ignored:

```text
experiments/inputs/few_shot_examples.jsonl
experiments/inputs/token-census-v1.json
experiments/results/**
```

The reference artifact is an **LLM-assisted, tri-model-adjudicated reference
dataset**, never human ground truth: all 200 frozen scoring records have
`human_audit=null` and no human-auditor event, so
`human_audit_status=not_performed` means that no independent human issue-level
validation is represented in that artifact. It makes no claim about work outside
the frozen reference. Prediction, reference-annotation, and product-view schemas
remain separate; maintainability findings never enter primary issue scoring.
The few-shot file contains exactly three bounded, provenance-verified snippets
from distinct calibration parents: clean, correctness, and runtime. "Verified"
means the frozen tri-model calibration pass plus a scripted re-execution, not
human verification. Full calibration programs and benchmark snippets are
rejected.

The versioned experiment contract is in
[`experiments/experiment-lock-v1.json`](experiments/experiment-lock-v1.json),
and the public data package is described in [`data/README.md`](data/README.md).

## Thesis distribution

Working thesis sources and intermediate publication artifacts are intentionally
not distributed in this repository. A final thesis PDF may be added later after
submission approval. The research implementation, frozen protocols, and
reproducibility contracts remain independently reviewable here.
