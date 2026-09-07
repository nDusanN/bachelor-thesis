# Canonical annotation stages

`benchmark/` and `calibration/` have identical three-stage contracts:

| File | Purpose |
|---|---|
| `teacher-proposals-v1.jsonl` | Initial issue proposals for every sample in the split |
| `critic-reviews-v1.jsonl` | Independent verification, revisions, rejections, and omission search |
| `adjudication-reviews-v1.jsonl` | Explicit decisions for every unresolved teacher/critic disagreement |

Only the merged, complete JSONL for each stage is canonical. Batch fragments,
failed attempts, retries, per-model exports, and temporary merge products must
be retained under `../internal/archive/`, not mixed into these directories.
