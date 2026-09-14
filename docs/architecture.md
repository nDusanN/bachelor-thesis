# System architecture

The repository has two deliberately separate runtime products:

1. `src/reviewer/` and `cli.py` implement the reproducible Python research
   backend.
2. `apps/vscode-extension/` implements the interactive VS Code demonstration
   client and consumes the compact review schema over an HTTP endpoint.

The extension does not import the Python package, read experiment outputs, or
access the private dataset. Interactive reviews are demonstration output and
never enter scientific scoring.

## Research flow

```text
canonical dataset + frozen reference + prompts + experiment config
                              |
                        preflight/lock
                              |
                  local Ollama experiment runner
                              |
             immutable manifest and per-task records
                              |
             deterministic matching and analysis
                              |
        aggregate, non-identifying publication artifacts
```

The approved public benchmark and calibration package is documented by
`data/README.md`. Generated few-shot exemplars, token census data, and raw run
outputs stay under ignored experiment paths documented by
`docs/mentor-sharing.md`. Public synthetic fixtures under `examples/` exercise
the same contracts with a compact smoke-test corpus.

## Reproducibility controls

- Generated schemas in `schemas/` are checked against source models.
- `experiments/experiment-lock-v1.json` binds static inputs by SHA-256.
- Preflight verifies dataset/reference coverage, exact model tags, runtime
  metadata, token eligibility, and a deterministic schedule.
- Task records are written atomically; invalid responses are recorded as
  failures rather than converted to empty predictions.
- Analysis uses frozen views and deterministic issue matching.

See `docs/operator-guide.md` for commands, `docs/methodology/` for scientific
protocols, and `apps/vscode-extension/README.md` for the product demo.
