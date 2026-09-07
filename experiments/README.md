# Experiment definitions

`experiments/` contains versioned plans, views, static-analysis settings, and
the frozen experiment lock. It does not contain publishable raw results.

| Path | Purpose |
|---|---|
| `configs/` | Smoke, primary, stability, ablation, and hardware configurations |
| `views/` | Predeclared analysis contrasts |
| `analysis-spec-v1.yaml` | Statistical analysis contract |
| `experiment-lock-v1.json` | Content-addressed methodology/input lock |
| `results/` | Ignored private execution output; only `.gitkeep` is tracked |

Use the commands in the root README and `docs/operator-guide.md`. Never send
`results/` as part of a mentor-safe package.
