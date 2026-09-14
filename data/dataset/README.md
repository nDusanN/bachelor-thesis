# Private working dataset layout

This nested directory is the private scientific working boundary. Except for
documentation, prompt text, and empty placeholders, its contents are ignored
by Git. The separately approved public snapshot is organized in the parent
[`data/`](../README.md) directory; authorization for that snapshot does not
cover additional local files under this working layout.

## Canonical paths

```text
data/dataset/
├── raw/
│   └── samples.jsonl
├── calibration/
│   ├── samples.jsonl
│   └── few_shot_examples.jsonl
├── annotation-stages/
│   ├── benchmark/
│   │   ├── teacher-proposals-v1.jsonl
│   │   ├── critic-reviews-v1.jsonl
│   │   └── adjudication-reviews-v1.jsonl
│   └── calibration/
│       ├── teacher-proposals-v1.jsonl
│       ├── critic-reviews-v1.jsonl
│       └── adjudication-reviews-v1.jsonl
├── reference/
│   ├── benchmark/
│   │   ├── reference-v1.jsonl
│   │   └── reference-v1-summary.json
│   └── calibration/
│       ├── reference-v1.1.jsonl
│       └── reference-v1.1-summary.json
├── prompts/
│   ├── pilot-v1.0/
│   └── frozen-v1.1/
├── summaries/
│   ├── benchmark/
│   └── calibration/
├── token_census/
│   └── token-census-v1.json
└── internal/
    └── archive/
```

`raw/samples.jsonl` is the ordered 200-program benchmark.
`calibration/samples.jsonl` is the disjoint 15-program calibration split.
These paths intentionally remain unchanged.

Each `annotation-stages/<split>/` directory contains only the three canonical
merged stage files: teacher proposals, independent critic reviews, and
adjudication reviews. Batch fragments, retries, exports, scratch files, and
other work products are non-canonical and belong under `internal/archive/`.

Each final reference is rebuilt from the corresponding three stage files.
`reference-v1-summary.json` and `reference-v1.1-summary.json` are no-code
summaries that record counts, provenance, reference kind, audit status, and
retained rejection history; they are descriptive companions, never scoring
inputs.

`summaries/<split>/` contains optional JSON summaries corresponding to the
canonical stage JSONL files. A summary reports aggregate counts and generation
provenance without replacing or modifying its stage file.

## Migrating an existing private working tree

This repository worktree does not contain the private payloads. On the machine
where they exist, run:

```bash
python scripts/dataset/reorganize_private_dataset.py --dry-run
python scripts/dataset/reorganize_private_dataset.py
```

The migration uses atomic same-filesystem moves, verifies SHA-256 before and
after every move, refuses collisions, and archives every unmapped legacy
artifact instead of deleting it.
