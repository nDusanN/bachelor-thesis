# Operational scripts

`scripts/` contains repository operations rather than importable research
logic.

| Directory/file | Purpose |
|---|---|
| `dataset/` | Build, validate, and consolidate dataset artifacts |
| `runpod/` | Controlled remote execution, transfer, verification, and cleanup |
| `export_schemas.py` | Generate/check public JSON Schemas |
| `experiment_lock.py` | Resolve and verify the frozen methodology lock |
| `token_census.py` | Build the generated token eligibility census |

Deployment environment files and generated transfer artifacts are ignored. Never
put credentials in an example configuration.
