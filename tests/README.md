# Backend tests

The Python suite covers research contracts, data separation, preprocessing,
experiment locking, runner durability, evaluation/statistics, publication,
RunPod operations, and thesis generation.

```bash
python -m pip install -r requirements.txt
python -m pytest -q tests
```

Tests use public synthetic fixtures or temporary data. Private student programs
must never be copied into this directory.
