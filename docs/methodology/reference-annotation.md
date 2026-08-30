# Frozen reference-annotation protocol

## Status and terminology

Version identifiers:

- reference structural schema: `reference-annotation-v1.0.0`
- annotation guideline: `annotation-guidelines-v1.1.0`
- Sol proposal prompt: `reference-proposal-v1.1.0`
- Opus critic prompt: `reference-critic-v1.1.0`
- Gemini adjudicator prompt: `reference-adjudicator-v1.1.0`

The artifact is an **LLM-assisted reference dataset**. Calling it purely human
ground truth would misrepresent its provenance. Raw proposal, critic, and
adjudication files are retained privately and linked from each frozen sample by
model identifier, timestamp, prompt/schema version, and SHA-256.

The structural schema remains v1.0.0 because the post-pilot freeze changes no
field or JSON layout. Guideline and prompt semantics are versioned separately.
Stage schemas accept the historical v1.0.0 pilot prompt identifiers so
consolidated calibration provenance remains truthful; all new annotation work
uses v1.1.0.

## Data separation and leakage controls

The 200 scored programs and 15 calibration programs are separate private
JSONL files. The calibration pool is selected from Drive submissions unused by
the benchmark. The builder and validator reject shared `code_sha256` values or
sample identifiers.

The calibration pool serves three purposes only:

1. the Sol -> Opus -> Gemini protocol pilot;
2. the single permitted guideline refinement;
3. the source of any few-shot examples.

No calibration program is scored. No scored program becomes a few-shot
example. Annotation agents do not receive outputs from any evaluated local
model. Evaluated-model configuration, prompts, and matcher are frozen before
the scored run. There is no OpenRouter annotation pipeline. Use of the corpus
for this research, including processing on remote infrastructure, is explicitly
authorized; that authorization does not cover redistribution, and the dataset is
not published.

## Calibration and freeze

Use all 15 disjoint calibration samples. Selection must span available academic
years, short/medium/long programs, and low/moderate/high or unknown structural
complexity. Selection is deterministic by stratum and SHA-256; record the
builder version and resulting stratum counts in the private manifest.

For each calibration sample:

1. GPT-5.6 Sol creates a `TeacherProposal`.
2. Claude Opus first forms an independent defect inventory, then confirms,
   revises, or rejects each proposal and adds omissions in a `CriticReview`.
3. Gemini considers only unresolved candidates and emits an
   `AdjudicationReview`.
4. Record failure modes, disagreements, missing fields, and taxonomy ambiguity.

After all 15:

1. make one documented guideline/prompt revision;
2. regenerate and test JSON Schemas;
3. freeze versions and model identifiers;
4. do not tune against any of the 200 scored samples.

## Sample eligibility and specification

Every sample records syntax validity, lines of code, length band, complexity
band, academic year when available, and a scoring scope.

| Scope | Operational meaning |
|---|---|
| `core` | Adequately bounded program suitable for headline metrics |
| `context_stress` | Valid but long/context-heavy; analyzed as stress evidence |
| `excluded` | Cannot support defensible scoring; reason is mandatory |

Length bands are fixed: short <=100 LOC, medium 101-400, long >400.

Specification availability is `available`, `partial`, or `unavailable`.
Spec-dependent issues must cite the exact requirement. If a specification is
unavailable, an accepted primary issue must be specification-independent.
Plausible but unstated assignment behavior is never promoted into the primary
reference set.

An unavailable **external assignment specification** is distinct from an
objective **internal program contract**. A concrete active user-visible menu
option, an explicit prompt that promises an operation, or explicit local
symmetry can establish `missing_required_behavior` when the claimed behavior is
visible and evidenced at precise lines. An active option routed to `pass`, an
empty body, or another no-op is eligible. Such an issue is spec-independent and
must cite the internal evidence in its rationale.

Cosmetic output, headings, inactive labels, and vague comments do not establish
a contract. Local symmetry must be explicit, not an inference that an
assignment probably required another feature.

## Primary taxonomy

Only objectively defensible defects enter primary scoring.

| Category | Fixed subtypes |
|---|---|
| `correctness` | `wrong_result`, `missing_required_behavior`, `boundary_condition`, `state_management`, `specification_violation` |
| `runtime` | `unhandled_exception`, `non_termination`, `invalid_input_handling`, `resource_leak` |
| `performance` | `time_complexity`, `space_complexity`, `avoidable_recomputation` |
| `security` | `injection`, `path_traversal`, `unsafe_deserialization`, `sensitive_data_exposure`, `insecure_randomness` |

An edge case is a trigger or condition, never an issue category.

### Severity

| Severity | Operational definition |
|---|---|
| `low` | Localized incorrect behavior, limited impact, easy workaround |
| `medium` | Wrong behavior on a valid non-central case or recoverable failure |
| `high` | Core behavior wrong, crashed, or hung on ordinary valid input |
| `critical` | Pervasive failure, data loss, or directly exploitable security impact |

Critical is intentionally rare. Every issue includes a separate severity
rationale tied to these definitions.

Loss of non-persisted interactive state that forces the user to re-enter valid
data is `medium`, not `low` merely because restarting or re-entry is possible.

### Required accepted-issue evidence

Each accepted primary issue contains:

- stable `<sample_id>:PRI-NNN` ID;
- category and subtype;
- severity and rationale;
- exact 1-based line range plus optional symbol;
- title, description, and code-grounded evidence;
- trigger and example input when applicable;
- expected and observed behavior;
- concrete remediation;
- verification method, status, and details;
- specification dependency and citation when dependent;
- confidence in `[0, 1]`.

Accepted issues must have `verification.status = verified`. Masked but
independently actionable defects may be retained only with an explicit
counterfactual trace or test.

## Secondary maintainability collection

Maintainability never affects primary precision, recall, or F1. The fixed
secondary categories are:

- `dead_code`;
- `duplication`;
- `excessive_complexity`;
- `excessive_length`.

Each finding states a reproducible criterion and evidence. A rating is optional
and legal only with a measurement:

| Finding | Reproducible baseline | Rating bands |
|---|---|---|
| Duplicate executable code | >=6 consecutive normalized executable lines | 6-15 minor, 16-30 moderate, >30 major duplicated lines |
| Function cyclomatic complexity | >10 | 11-15 minor, 16-20 moderate, >20 major |
| Function length | >60 executable LOC | 61-100 minor, 101-150 moderate, >150 major |
| Dead code | AST/control-flow evidence of unreachability or unused definition | normally unrated; rate only with a declared count metric |

Subjective style, naming preference, and documentation taste are excluded.

## Full 200-sample annotation

Only after the calibration freeze:

1. Sol proposes all 200 samples.
2. Opus independently checks every issue and searches for omissions.
3. Confirmed candidates and non-disputed critic omissions are accepted with
   recorded history.
4. Critic revisions/rejections always require adjudication. A critic omission
   requires adjudication only when its stable ID is explicitly included in the
   adjudication input. The consolidator rejects missing required decisions and
   unknown adjudication IDs.
5. A sample is `verified_clean` only after both proposal and omission-search
   passes find no accepted primary defect.
6. Freeze each `ReferenceAnnotation`; rejected candidates remain in its history
   but are excluded by the evaluator.

## Blind author audit

The author independently reviews 30 programs with code/specification only,
before seeing reference labels or evaluated-model outputs:

- 15 selected by a recorded random seed;
- 7 highest-disagreement samples;
- 4 verified-clean candidates;
- 4 longest/context-stress samples.

Deduplicate selections and backfill within the same stratum. Report issue-level
agreement, correction rate, clean/defective agreement, and all changes caused
by the audit. The audit strengthens the reference set but does not turn the
entire dataset into human ground truth.

## Private artifact layout

Suggested ignored files:

```text
data/dataset/annotations/teacher-proposals-v1.jsonl
data/dataset/annotations/critic-reviews-v1.jsonl
data/dataset/annotations/adjudication-reviews-v1.jsonl
data/dataset/adjudicated/reference-v1.jsonl
```

Do not put source code into committed examples, logs, test snapshots, or issue
reports.

Use `scripts/dataset/consolidate_annotations.py` to construct the final JSONL.
It verifies source hashes and exact teacher/critic coverage, applies critic
revisions and explicit adjudication decisions, retains rejected candidates,
and refuses to auto-accept revise/reject disagreements.

For the historical calibration pilot only:

```bash
python scripts/dataset/consolidate_annotations.py \
  --samples data/dataset/calibration/samples.jsonl \
  --teacher-proposals data/dataset/annotations/calibration-teacher-proposals-v1.jsonl \
  --critic-reviews data/dataset/annotations/calibration-critic-reviews-v1.jsonl \
  --adjudication-reviews data/dataset/annotations/calibration-adjudication-reviews-v1.jsonl \
  --output data/dataset/adjudicated/calibration-reference-v1.1.jsonl \
  --expected-count 15 \
  --allow-pilot-v1 \
  --adjudicator-model gemini-model-not-recorded
```

`--allow-pilot-v1` exists only to retain truthful v1.0.0 pilot prompt
provenance. Omit it for the 200-sample pass; the CLI then rejects any stage
artifact not produced by the frozen v1.1.0 prompts. Even with the override,
teacher, critic, and any adjudicator record for a sample must use the same
prompt generation; mixed-stage provenance fails closed.

The calibration stage artifacts did not retain the exact Gemini model
identifier. The explicit `gemini-model-not-recorded` sentinel preserves that
provenance gap without inventing a model. Exact model identifiers are mandatory
before the full 200-sample pass begins.
