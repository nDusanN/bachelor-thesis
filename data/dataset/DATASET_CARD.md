# Private dataset card

## Purpose and access

This restricted research dataset supports controlled evaluation of local LLMs
as reviewers of Python student programs from ETF's Algorithms and Data
Structures 1 course. Student source code is not redistributable merely because
identifiers were removed.

## Version 0.2.0

| Split | Size | Use | Git status |
|---|---:|---|---|
| Scored benchmark | 200 | Final experiments only | ignored/private |
| Calibration | 15 | Sol-Opus-Gemini pilot and few-shot examples | ignored/private |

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
**LLM-assisted reference dataset**, not purely human ground truth.

## Annotation protocol

1. Use all 15 calibration samples for the GPT-5.6 Sol proposal, Claude Opus
   independent criticism, and Gemini disagreement-adjudication pilot.
2. Refine the guideline exactly once from pilot evidence.
3. Freeze schema, prompts, model identifiers, and evaluator configuration.
4. Sol proposes labels for all 200 scored samples without seeing evaluated
   model outputs.
5. Opus verifies each proposal and searches for omissions.
6. Resolve and record every disagreement before scoring.
7. The author blindly reviews a stratified 30-sample subset.

Few-shot exemplars may only be selected from the 15 calibration programs. They
must never be copied from the scored benchmark. The frozen prompt uses exactly
three compact, provenance-verified snippets from distinct calibration parents:
one independently verified clean snippet, one correctness issue, and one
runtime issue. A clean snippet does not assert that its whole parent is clean.

## Scope and sharing

Every program receives eligibility metadata and one scope:

- `core`: primary benchmark;
- `context_stress`: long/context-heavy stress analysis;
- `excluded`: not scored, with a recorded reason.

Raw code, proposal output, critic output, adjudication output, and frozen
private references remain ignored. Share only aggregate results and
non-identifying derived statistics unless explicit authorization permits more.
