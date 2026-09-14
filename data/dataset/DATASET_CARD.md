# Private dataset card

## Purpose and access

This restricted research dataset supports controlled evaluation of local LLMs
as reviewers of Python student programs from ETF's Algorithms and Data
Structures 1 course. Student source code is not redistributable merely because
identifiers were removed.

## Version 0.2.1

| Split | Size | Use | Git status |
|---|---:|---|---|
| Scored benchmark | 200 | Final experiments only | ignored/private |
| Calibration | 15 | Sol-Opus-Gemini pilot and few-shot examples | ignored/private |

Version 0.2.1 changes no sample, no label, and no schema. It records the
human-audit status represented by the promoted final reference artifact.

The first 68 benchmark samples are recovered from the legacy draft. The other
132 benchmark samples are selected deterministically and approximately evenly
across available 2019/20, 2020/21, and 2021/22 cohorts. The 15 calibration
programs are then selected from unused Drive submissions. Exact duplicate code
is removed by SHA-256, and the builder rejects any hash or identifier shared by
the two splits.

All raw records are syntactically valid and initially contain:

```json
{"annotation": {"status": "unlabeled", "ground_truth": null}}
```

That raw placeholder is retained for compatibility with the corpus builder.
Scientific labels live in separate reference artifacts and are called an
**LLM-assisted, tri-model-adjudicated reference dataset**, never human ground
truth.

## Reference status

`human_audit_status: not_performed`. `reference_kind: LLM-assisted,
tri-model-adjudicated`. The `human_audit` field is `null` on all 200 frozen
scoring records, and no issue history contains a human-auditor event. Therefore
no independent human issue-level validation is represented in this artifact and
no human-agreement, correction, or clean/defective agreement figure may be
reported from it. This statement is scoped to the frozen reference and does not
characterize annotations or drafts outside it.

| Private artifact | Content |
|---|---|
| `data/dataset/reference/benchmark/reference-v1.jsonl` | Promoted final 200-sample reference, byte-identical to the validated pre-audit build |
| `data/dataset/reference/benchmark/reference-v1-summary.json` | No-code summary: audit status, reference kind, counts, stage provenance, rejected history |
| `data/dataset/internal/archive/legacy-layout-YYYYMMDD/human_audit/audit-status-v1.1.json` | Optional private provenance record retained from the legacy layout; not incorporated into the frozen scoring reference |

Frozen composition: 200 samples, 133 `core` and 67 `context_stress`; 889
accepted primary issues and 21 rejected candidates retained in history; 193
samples contain defects and 7 are `verified_clean`; zero unresolved candidates.

## Annotation protocol

1. Use all 15 calibration samples for the GPT-5.6 Sol proposal, Claude Opus
   independent criticism, and Gemini disagreement-adjudication pilot.
2. Refine the guideline exactly once from pilot evidence.
3. Freeze schema, prompts, model identifiers, and evaluator configuration.
4. Sol proposes labels for all 200 scored samples without seeing evaluated
   model outputs.
5. Opus verifies each proposal and searches for omissions.
6. Resolve and record every disagreement before scoring.
7. A human review can affect reported validation only when its decisions and
   provenance are incorporated into a new frozen reference version. The scoring
   reference used here contains no such represented pass.

Few-shot exemplars may only be selected from the 15 calibration programs. They
must never be copied from the scored benchmark. The frozen prompt uses exactly
three compact, provenance-verified snippets from distinct calibration parents:
one clean snippet, one correctness issue, and one runtime issue. "Verified"
here means the frozen tri-model calibration pass plus a scripted re-execution,
not human verification. A clean snippet does not assert that its whole parent
is clean.

## Scope and sharing

The approved canonical public snapshot is published in the parent
[`data/`](../README.md) directory with a SHA-256 manifest. The paths documented
below are the private working sources; local additions and calibration
artifacts are not included in that authorization.

Every program receives eligibility metadata and one scope:

- `core`: primary benchmark;
- `context_stress`: long/context-heavy stress analysis;
- `excluded`: not scored, with a recorded reason.

Working copies of raw code, proposal output, critic output, adjudication output,
and frozen references remain ignored here. Do not share any additional local
artifact unless explicit authorization permits it.
