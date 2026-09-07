# Operational scripts

`scripts/` contains repository operations rather than importable research
logic.

| Directory/file | Purpose |
|---|---|
| `dataset/` | Build, validate, and consolidate private dataset artifacts |
| `runpod/` | Controlled remote execution, transfer, verification, and cleanup |
| `azure/` | Legacy Azure preflight |
| `export_schemas.py` | Generate/check public JSON Schemas |
| `experiment_lock.py` | Resolve and verify the frozen methodology lock |
| `token_census.py` | Build the private token eligibility census |

Deployment environment files and private transfer artifacts are ignored. Never
put credentials in an example configuration.

To migrate legacy private annotation files into the canonical split layout
without deleting batch/provenance artifacts:

```bash
python scripts/dataset/reorganize_private_dataset.py --dry-run
python scripts/dataset/reorganize_private_dataset.py
```
