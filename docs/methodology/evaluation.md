# Frozen evaluation and experiment protocol

## Inputs and output contract

Evaluated local models emit `review-prediction-v1.0.0`:

- `issues`: compact primary predictions with `issue_type`, severity, line range,
  description, evidence, trigger, and suggestion;
- `quality_findings`: fixed secondary maintainability findings.

There is no model-generated verdict. The VS Code adapter derives diagnostics
and `final_verdict` from validated output. `quality_findings` bypass the
primary evaluator by construction.

## Deterministic candidate matching

The matcher is versioned as `deterministic-matcher-v1.0.0`.

1. Normalize the prediction `issue_type` and reference category. Accepted
   aliases such as `runtime_reliability` normalize to `runtime`.
2. Compare original 1-based line ranges.
3. When source is available, derive the innermost containing Python
   function/class symbol with `ast`; the evaluated model does not generate a
   symbol.
4. Create a candidate only when category matches and either line ranges overlap
   or symbols match.
5. Automatically accept only one-to-one candidates with line overlap and no
   symbol conflict.
6. Leave symbol-only, symbol-conflicting, and many-to-many components as
   explicit ambiguous candidate pairs.

Ambiguous pairs do not silently become true positives. A recorded semantic
adjudication may accept or reject only those candidate pairs and must preserve
one-to-one matching. Final reported metrics require zero unresolved pairs.
The author audits a stratified sample of these decisions. No opaque LLM judge
is the sole matcher.

## Primary metrics

For sample `i`, let `TP_i`, `FP_i`, and `FN_i` be final issue counts.

- micro precision: `sum(TP) / (sum(TP) + sum(FP))`
- micro recall: `sum(TP) / (sum(TP) + sum(FN))`
- micro F1: harmonic mean of micro precision and recall
- macro precision/recall/F1: arithmetic mean of per-sample values

Per-sample convention:

- no prediction and no reference issue is a correct clean result with
  precision=recall=F1=1;
- predictions on a reference-clean sample yield zero recall/F1;
- missing all issues on a defective sample yields zero precision/F1.

Report both micro and macro results. Micro issue F1 is the headline detection
measure; macro F1 exposes sample-level variation.

If frozen `verified_clean` controls exist, also report sample-level clean false
positive rate:

`clean samples with >=1 predicted primary issue / all verified-clean samples`.

## Secondary quality metrics

- exact severity agreement among true-positive issue pairs;
- exact line-range localization accuracy among true positives;
- optional subtype analysis is reference-only and is not inferred from compact
  predictions;
- unresolved candidate-pair count, which must be zero for a final table.

## Operational metrics

For every run record:

- JSON syntax validity;
- Pydantic/schema validity;
- successful Ollama inference latency from the response `total_duration`
  (transport retry count is reported separately);
- prompt and completion token counts;
- Ollama completion-token throughput using `eval_duration`;
- error type.

JSON/schema validity and attempt-success rates use every measured attempt,
including preserved failed attempts before an operator-approved retry. They are
not computed only from the final successful records.

The runner atomically writes one strict JSON task record containing the raw
response, validated prediction, model metadata, operational measures, and
unresolved candidate pairs. JSONL and CSV are atomically rebuilt convenience
projections, never the source of truth. Invalid responses remain explicit
failed records and never become empty successful predictions.

For the unattended acquisition, the frozen execution policy is
`continue_after_task_failure=true`. An expected per-task JSON, prediction-schema,
transport, coordinate, context-budget, or completion-truncation failure is
persisted and later independent scheduled tasks continue. This is continuation,
not retry: the failed attempt stays current and no schema/model output is called
again unless the operator later supplies `--resume --retry-failed`. Runtime
model digest/context/placement mismatches and manifest, hash, storage,
configuration, evaluator, or record corruption remain fatal because continuing
would mix treatments or damage provenance. Any failed record makes the summary
non-final and blocks final analysis.

Repeatability is measured on repeated identical runs by mean pairwise Jaccard
similarity of primary structured signatures
`(issue_type, severity, line_start, line_end)`. Secondary quality findings are
excluded. Report issue-count variation alongside Jaccard. Use a fixed,
predeclared operational subset rather than multiplying every research cell.

## Statistical analysis

All comparisons are paired by sample.

1. Report 95% paired bootstrap percentile confidence intervals with 10,000
   resamples and a recorded seed for mean per-sample metric differences.
2. Use two-sided paired Wilcoxon signed-rank tests on per-sample F1 for planned
   contrasts.
3. Apply Holm step-down correction across the family of planned tests.
4. Report matched-pairs rank-biserial correlation as effect size, not only
   p-values.
5. Include raw paired distributions and confidence intervals; do not equate
   non-significance with equivalence.

The utilities in `reviewer.evaluation.statistics` implement these rules.

## Manageable experiment matrix

Three frozen local models are used through `model_1`, `model_2`, and `model_3`.
Exact Ollama tags and exposed digests are frozen only after hardware/model
preflight; committed configs deliberately contain environment placeholders
rather than fabricated final tags. Intended candidates are
`qwen2.5-coder:7b` (anchor), `codellama:7b-instruct`, and `llama3.1:8b`.

One primary schedule acquires nine unique conditions: for each model, raw
zero-shot once, raw few-shot once, and static-analysis zero-shot once. RQ1 reads
the three shared raw-zero baselines; RQ2 pairs each baseline with raw few-shot;
RQ3 pairs the same baseline with static zero-shot. The six baseline appearances
in the RQ views are references to three records, not duplicate inference.
Context reduction uses only the anchor model on context-stress samples.

Few-shot input contains exactly three bounded compact snippets from distinct
parents in the private 15-program calibration pool: clean, objective
correctness, and objective runtime. Their `verification` block records the
frozen tri-model calibration pass plus a scripted re-execution; it is never a
human verification claim. Parent ID/hash, exact
contiguous range or unique AST symbol, snippet text/hash, prediction schema and
rendered size are validated. Full calibration programs, synthetic examples,
unbalanced labels, and any benchmark provenance are rejected.
The lock/run manifest records the rendered exemplar SHA-256, byte/character
count and deterministic whitespace-token count; actual tokenizer-dependent
prompt tokens are recorded by Ollama for every inference.

## Reproducibility controls

The runner creates an immutable `run-manifest-v1.0.0` before the first model
call. Freeze and record:

- exact Ollama model tags and, when available, model digests;
- prompt, prediction schema, reference schema, and matcher versions;
- temperature and seed;
- Python, Ollama, pylint, and hardware versions;
- RunPod image, network volume identity, driver and CUDA compatibility version
  when RunPod is the execution host;
- sample/reference SHA-256 values;
- experiment YAML hash, deterministic schedule, per-sample source/reference
  hashes, and atomic task-record contract.

The runner fails when a frozen model is missing instead of pulling a possibly
changed model during an experiment. A common character budget and fixed Ollama
context/output settings apply across model slots. Direct overflow is recorded
per acquired condition. Each planned contrast then uses the intersection of
eligible sample IDs for its two sides, so the shared baseline can still serve
another RQ view without creating unequal pairs. No hidden source truncation is
permitted. Context reduction preserves original line coordinates.

## Limitations to report

- The reference dataset is LLM-assisted and tri-model-adjudicated. The planned
  30-sample blind author audit was **not performed** because of time
  constraints, so no part of it is independently validated by a human at issue
  level and no human-agreement figure exists (`human_audit_status:
  not_performed`).
- One ETF course/assignment family limits external validity.
- Missing or partial specifications constrain which correctness claims are
  defensible.
- Three small local models do not represent all code-review LLMs.
- Deterministic location/category matching can miss semantically identical
  issues expressed at distant but related lines; manual adjudication mitigates
  rather than eliminates this.
- Static-analysis augmentation may privilege defects visible to the selected
  pylint version.
- Verified-clean controls establish only "no defect found under this protocol,"
  not mathematical absence of every bug.
- Local hardware, quantization, and Ollama versions can affect latency and
  output stability.

  Before selecting the final execution environment, a separate deterministic
  short/medium/long hardware smoke may compare VRAM fit and actual CPU/GPU
  placement on candidate machines. Its cross-hardware latency is diagnostic only.
  Every paired final condition must run on one fixed hardware/software environment.
  RunPod is only execution infrastructure, not an experimental factor. The
  public/calibration hardware smoke is not included in scored research results.
