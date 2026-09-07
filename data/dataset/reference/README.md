# Frozen references

`benchmark/reference-v1.jsonl` is the final 200-record scoring reference.
`calibration/reference-v1.1.jsonl` is the final 15-record calibration reference.
Both are rebuilt from their split's canonical annotation stages.

Each adjacent `*-summary.json` is a no-code aggregate companion. It explains
sample/issue counts, stage and model provenance, audit status, reference kind,
and rejected-history counts. Summaries document a reference but never replace
the JSONL used by validation or scoring.
