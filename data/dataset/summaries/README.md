# Canonical stage summaries

Optional summaries are grouped by split and named after their source stage:

```text
benchmark/teacher-proposals-v1-summary.json
benchmark/critic-reviews-v1-summary.json
benchmark/adjudication-reviews-v1-summary.json
calibration/teacher-proposals-v1-summary.json
calibration/critic-reviews-v1-summary.json
calibration/adjudication-reviews-v1-summary.json
```

Each summary records aggregate coverage/counts and generation provenance for
one canonical JSONL. It must contain no student source. A summary is
informational and is never accepted as a substitute for stage records.
