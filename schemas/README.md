# JSON Schemas

These generated schemas are the public contracts shared by the Python research
backend and external consumers.

```bash
python scripts/export_schemas.py --check
```

The VS Code extension carries a runtime snapshot of
`review-prediction-v1.schema.json`; its build fails if that snapshot drifts
from this canonical file.
