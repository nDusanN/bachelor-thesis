# Operational scripts

`scripts/` contains repository operations rather than importable research
logic.

| Directory/file | Purpose |
|---|---|
| `dataset/` | Build, validate, and consolidate dataset artifacts |
| `export_schemas.py` | Generate/check public JSON Schemas |
| `experiment_lock.py` | Resolve and verify the frozen methodology lock |
| `token_census.py` | Build the generated token eligibility census |

Never put credentials in an example configuration.
