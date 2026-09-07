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

The matched short/medium/long
[hardware and Azure runbook](hardware-and-azure-runbook.md) remains useful for
capacity comparisons. The work PC, development Mac, and Azure rows are
diagnostics only; the selected final paired cells execute on one frozen RunPod
Secure Cloud RTX 4090 environment.

For the selected one-pod RunPod Secure Cloud path, follow the
[production overnight runbook](runpod-overnight-runbook.md). It pins and records
the image/Ollama installer, uses a persistent network volume, keeps Ollama on
loopback, transfers only an explicit private-data allowlist with SHA verification,
and arms an official stop-API cost guard without starting scored inference.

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
  experiments/configs/primary_matrix.yaml \
  experiments/configs/stability_subset.yaml \
  experiments/configs/ablation_context_reduction.yaml \
  --hourly-rate-usd 0.658 \
  --output experiments/results/execution-estimate.json
```

The estimate uses measured p50/p90 latency by model slot. Use p90 for time and
cost planning; it is an empirical planning quantile, not a confidence interval.
The primary workload is `9 × eligible_core + 9 warm-ups`, not 15 cells per
sample. At 133 core samples this avoids 798 duplicate baseline calls.

## 4. Preflight frozen private inputs

Place the separately finalized artifacts at:

```text
data/dataset/raw/samples.jsonl
data/dataset/reference/benchmark/reference-v1.jsonl
data/dataset/calibration/samples.jsonl
data/dataset/calibration/few_shot_examples.jsonl
data/dataset/token_census/token-census-v1.json  # generated pre-freeze
```

Before any scored inference, complete the Serbian
[experiment-freeze checklist](checklista-zamrzavanja-eksperimenta.md).
`experiments/experiment-lock-v1.json` already resolves every dataset input —
benchmark, final reference, calibration pool, few-shot exemplars, their rendered
metadata, and the derived core/stability/context subsets — with
`resolve-inputs`, which touches no model and runs no inference:

```bash
python scripts/experiment_lock.py resolve-inputs
python scripts/experiment_lock.py verify --allow-unresolved
```

Exactly fourteen placeholders remain: three model slots × tag/digest/
quantization/advertised context, `lock.environment.runtime`, and the generated
token-census hash. The detached RunPod freeze workflow generates/resumes the
content-free census, then `finalize` resolves all fourteen on the measurement
machine. Offline preflight verifies
every already locked hash; online scored preflight refuses until the lock is
finalized, committed, clean, and identical to the chosen machine.

Validate the one deduplicated primary acquisition config without Ollama:

```bash
python cli.py run experiments/configs/primary_matrix.yaml --dry-run
python cli.py run experiments/configs/stability_subset.yaml --dry-run
python cli.py run experiments/configs/ablation_context_reduction.yaml --dry-run
```

Preflight fails if a sample/reference is missing, a hash or schema differs, code
is duplicated or invalid, scopes are empty, or calibration overlaps the scored
benchmark. Few-shot validation requires exactly three bounded compact snippets
from distinct calibration parents: one clean snippet, one correctness issue,
and one runtime issue. "Verified" means the frozen tri-model calibration pass
plus a scripted re-execution, never human verification. Parent ID/hash, exact line range
or AST symbol, snippet text/hash, labels, and total rendered size all fail
closed on mismatch. Context overflow is explicit; each RQ contrast is analyzed
only on the intersection of sample IDs eligible for both conditions, while the
shared baseline remains available to the other RQ views.

The census uses exact rendered requests and model-specific tokenizers:

```bash
python scripts/token_census.py \
  --output data/dataset/token_census/token-census-v1.json \
  --progress /workspace/runpod-state/freeze/current/token-census-progress.json
```

It performs unscored one-token calls with `truncate=false`, using
`num_ctx=16384` for primary and `num_ctx=32768` for the longer ablation
requests. It stores no code/prompt/output and marks requests above 6,656 tokens
ineligible before the scored schedule is built. A missing census, changed
request hash/config/model/Ollama version, or eligibility mismatch blocks scored
preflight. The hardware smoke may record either a hard Ollama context rejection
or a successful long response above the fixed 6,656-token input budget as typed
capacity evidence; short and medium probes must still succeed on GPU for all
slots. This exception is limited to unscored measured smoke tasks in the
declared long band.

The hardware benchmark also preserves response-present JSON/schema/completion/
coordinate failures as `diagnostic_failure` only when the response verifies the
exact model, context, and full-GPU placement. Such a record remains an
operational output-quality finding but supplies hardware placement/latency
evidence. Public smoke remains schema-strict, and scored output failures remain
failed tasks.

The canonical census has 1,331 requests: 1,197 primary and 134 ablation.
Stability reuses the hash-identical primary baseline facts for its frozen
20-sample subset rather than making 60 redundant model calls. The census counts
requests already excluded by the character policy as well, so the artifact
contains complete token facts rather than treating the character proxy as
tokenizer evidence. Before bulk acquisition, two consecutive identical probes
must report the same count; a cache-sensitive `prompt_eval_count` aborts.

Character-policy exclusion never replaces a census prompt with an empty
placeholder. Every selected request is preprocessed and fully rendered through
the same prompt builder before exclusion is recorded; excluded tasks remain
unsent during scored acquisition, but their census hashes and token facts refer
to that exact full prompt. Blank or hash-inconsistent census prompts fail before
an Ollama request.

Once the complete census request set and every config/model-tag/prompt identity
validate, frozen token eligibility is authoritative over the coarse character
guard. Eligible requests are reconciled to `excluded=false` without changing
their request ID, prompt hashes, or sizes; ineligible requests receive the
frozen token reason. If no census is loaded, coarse guards still apply.

The approved pre-results primary census contains 1,197 unique requests: 1,081
eligible and 116 excluded, with 1,045/3,712/6,617.8/9,340 token
min/p50/p90/max and no 16,384-context probe overflow or error. Eligible counts
by slot are 366/399 (Qwen), 330/399 (CodeLlama), and 385/399 (Llama); by
condition they are 380/399 baseline, 343/399 few-shot, and 358/399 static.
Every cell retains all 19 short samples and all exclusions are medium. Frozen
paired intersections are 120 for the three-model baseline; 118/101/124 for
few-shot versus baseline; and 121/109/128 for static versus baseline.

The approved ablation census has 134 requests. Full context retains 11/67 and
reduced context 40/67; their paired quality/token/latency comparison therefore
uses the common 11, while the 29-sample eligibility gain is reported as a
separate operational outcome. Full/reduced token min/p50/p90/max are
5,486/8,457/17,114.4/50,223 and 1,734/5,942/12,431/49,772. Two requests exceed
even the 32,768 diagnostic context and are captured as typed overflow counts.

The census records the clean source commit on which it was generated. Freezing
its SHA-256 necessarily creates the next commit, so the scored run commit is one
commit later rather than being circularly embedded in the census itself. The
frozen lock authenticates the census bytes and current code/config hashes; every
run manifest preserves both the census source commit and the frozen run commit.

The generator's internal offline prompt preparation and the finalizer's
internal aggregate derivation remove cloud/runtime identity variables so an
intentionally unprobed GPU is not represented as a RunPod runtime. Exact model
tags remain resolved, while the census separately records live Ollama/model
facts; lock finalization still performs the normal full online RunPod runtime
probe before that internal derivation.

Ollama 0.33.2 hard-overflow HTTP 400 responses are accepted in either observed
form: a direct error object, or one bounded JSON-string-encoded object
containing the nested error detail. Malformed, non-object, over-sized, or
unrelated envelopes remain non-retryable protocol failures.

Select the three snippets using calibration sources and their independent
verification only, before any benchmark prediction/result is available.
Benchmark access in the loader is limited to ID/SHA disjointness validation, not
exemplar selection. The run manifest records the rendered exemplar SHA-256,
character/byte count and deterministic whitespace-token count; Ollama's actual
model-token count remains part of each response record.

Run online preflight immediately before each experiment to freeze hardware and
model metadata:

```bash
python cli.py preflight experiments/configs/primary_matrix.yaml \
  --output experiments/results/primary-preflight.json
```

Keep preflight reports outside the configured run directory, which must be empty
for a new immutable run.

## 5. Execute, resume, and inspect

```bash
python cli.py run experiments/configs/primary_matrix.yaml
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
python cli.py run experiments/configs/primary_matrix.yaml --resume
```

Transport retries happen automatically within the configured per-sample total
timeout. The frozen `continue_after_task_failure: true` policy persists expected
model JSON/schema/transport/task failures and continues later independent tasks;
failed records never enter scoring and keep the summary non-final. Runtime
digest/context/placement, manifest/hash/storage/configuration, evaluator, and
record invariants still abort the batch. JSON/schema failures are never retried
automatically. Inspect the preserved task record first; only then authorize a
new preserved attempt:

`response.raw_response` preserves the exact decoded Ollama message string,
including leading/trailing and Unicode whitespace. Only that field opts out of
shared schema whitespace stripping; its SHA-256 covers the exact stored UTF-8
bytes. A mismatch is corruption and remains fatal.

```bash
python cli.py run experiments/configs/primary_matrix.yaml \
  --resume --retry-failed
```

## 6. Produce final analysis

```bash
python cli.py analyze experiments/results/primary_matrix \
  --output experiments/results/primary-analysis.json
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
python cli.py analyze experiments/results/primary_matrix \
  --adjudications experiments/results/primary-match-adjudications.jsonl \
  --output experiments/results/primary-analysis.json
```

Analysis validates every decision against the deterministic candidate set and
records the adjudication file hash. It reports micro/macro issue metrics with
bootstrap intervals and planned paired
contrasts with 10,000 seeded bootstrap resamples, two-sided Wilcoxon signed-rank
tests, Holm family-wise correction across all nine planned primary contrasts,
and matched-pairs
rank-biserial effect size. One analysis artifact contains `RQ1`, `RQ2`, and
`RQ3` views over the shared nine-condition acquisition. The stability config
uses three repetitions on a deterministically selected 20-sample operational
subset; it does not multiply the full research matrix.
