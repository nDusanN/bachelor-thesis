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

Raw model message content is persisted without leading/trailing whitespace or
Unicode normalization. Its SHA-256 covers the exact UTF-8 encoding of that
stored string, and record validation rejects any later content/hash drift.
Invalid JSON/schema output retains the same exact raw string while remaining a
failed task.

Every Ollama chat sets top-level `truncate=false`. Ollama's structured
`exceed_context_size_error` is parsed with `n_prompt_tokens` and `n_ctx` and is
never treated as a transient transport error. Ollama 0.33.2 may return the
detail directly or as one JSON-string-encoded nested `error` object; parsing is
bounded to one decode and one unwrap, while malformed or unrelated envelopes
remain permanent protocol failures. Before the lock is finalized, a
resumable diagnostic census sends each exact rendered scored request with the
same JSON schema at temporary `num_ctx=16384` for primary and `32768` for
ablation, `num_predict=1`, and `truncate=false`. Its private artifact stores
only experiment/request/sample/condition/model identities, prompt hashes, token
count, probe-overflow facts, and eligibility—never source, prompt text,
generated content, or score. Eligibility is frozen as
`prompt_tokens <= 8192 - 1536 = 6656`.

All 1,331 canonical request identities are counted (1,197 primary and 134
ablation), including requests already excluded by the separate character
policy. The stability subset reuses exact primary-baseline facts after matching
sample/model and system/user prompt hashes, avoiding 60 redundant probes. This
keeps the tokenizer census complete and prevents the character proxy from being
mistaken for model-specific token evidence. Two identical probes must report
the same count before acquisition continues, making cache-sensitive usage
metrics a fail-closed error.

Pre-excluded requests retain their complete preprocessed/rendered prompt solely
for identity and diagnostic counting. They are not sent during scored
acquisition. The census refuses blank placeholders and verifies that stored
system/user hashes and sizes match the exact strings submitted to Ollama.
After that complete identity validation, exact frozen token eligibility becomes
authoritative: a token-eligible request is reconciled to a sendable prepared
request even if the coarse character guard had excluded it, while a
token-ineligible request keeps the frozen token reason. Without a census, the
coarse guard remains the fail-safe.

The approved pre-results primary diagnostic counted 1,197 unique requests:
1,081 eligible and 116 excluded. Token min/p50/p90/max was
1,045/3,712/6,617.8/9,340, with no probe overflow or error at 16,384. Eligible
cell counts were Qwen 127/118/121, CodeLlama 120/101/109, and Llama
133/124/128 for baseline/few-shot/static respectively. All 19 short samples fit
every cell; all token exclusions were medium. The resulting common
intersections were 120 for the three baseline models, 118/101/124 for RQ2 by
model, and 121/109/128 for RQ3 by model. These are frozen eligibility facts,
not model-quality outcomes.

For context ablation, 11/67 full-context and 40/67 reduced-context requests fit
the final budget. The paired F1/token/latency analysis uses only their common
11; the 29/67 reduction eligibility gain is a separate operational outcome.
Full/reduced token min/p50/p90/max was
5,486/8,457/17,114.4/50,223 and 1,734/5,942/12,431/49,772. Two requests exceeded
the 32,768 diagnostic context; their structured `n_prompt_tokens` facts were
captured without truncation.

Primary token exclusions are condition-specific; each predeclared contrast
still uses the intersection of eligible sample IDs on its two sides, so a shared
baseline can remain available to another view. Stability and context ablation
apply paired exclusion across their variants. Intentional exclusions are
records, not task failures; final analysis reports scheduled/included/excluded
coverage by variant and remains final when every included task succeeds.

The census identifies the clean source commit used to generate it. Freezing the
census hash creates the next commit, which becomes the scored run commit;
embedding that future commit in the hashed census would be circular. The frozen
lock instead authenticates the census bytes and the current code/config
artifacts, while each run manifest records both source and run commits.

For the unattended acquisition, the frozen execution policy is
`continue_after_task_failure=true`. An expected per-task JSON, prediction-schema,
transport, coordinate, or completion-truncation failure is
persisted and later independent scheduled tasks continue. This is continuation,
not retry: the failed attempt stays current and no schema/model output is called
again unless the operator later supplies `--resume --retry-failed`. Runtime
model digest/context/placement mismatches and manifest, hash, storage,
configuration, evaluator, or record corruption remain fatal because continuing
would mix treatments or damage provenance. Any failed record makes the summary
non-final and blocks final analysis.
An unexpected runtime context overflow or post-response prompt count above the
frozen census budget is also fatal drift, not an ordinary model-output failure.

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
- token-census SHA-256, exact per-request model token counts and eligibility;
- experiment YAML hash, deterministic schedule, per-sample source/reference
  hashes, and atomic task-record contract.

The runner fails when a frozen model is missing instead of pulling a possibly
changed model during an experiment. A common character budget, frozen
model-specific token census, and fixed Ollama context/output settings apply
across model slots. Direct overflow is excluded before inference. Each planned
contrast then uses the intersection of
eligible sample IDs for its two sides, so the shared baseline can still serve
another RQ view without creating unequal pairs. No hidden source truncation is
permitted. Context reduction preserves original line coordinates.

## Limitations to report

- The reference dataset is LLM-assisted and tri-model-adjudicated. All 200
  frozen scoring records have `human_audit=null` and no human-auditor event, so
  no independent human issue-level validation is represented in the artifact
  and no human-agreement figure can be derived from it
  (`human_audit_status: not_performed`). This does not characterize work outside
  the frozen reference.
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
  An expected long-prompt hard Ollama rejection or successful response above the
  fixed input budget is recorded as a typed capacity finding, not a failed
  inference. The record preserves prompt tokens, effective limit, and limit
  source. This exception applies only to declared unscored smoke bands; every
  model must still complete the short and medium probes with full GPU placement,
  and the same event during scored work remains fatal drift.
  A response-present JSON/schema/completion/coordinate failure may be retained
  separately as `diagnostic_failure` only in the configured hardware benchmark
  when exact full-GPU/model/context placement is verified. It counts as
  placement and latency evidence, not as a valid review. Public smoke remains
  schema-strict and scored output failures remain failed tasks.
  Every paired final condition must run on one fixed hardware/software environment.
  RunPod is only execution infrastructure, not an experimental factor. The
  public/calibration hardware smoke is not included in scored research results.
