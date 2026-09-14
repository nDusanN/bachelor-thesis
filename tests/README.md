# Backend tests

The Python suite covers research contracts, data separation, preprocessing,
experiment locking, runner durability, evaluation/statistics, publication,
and token-census generation.

```bash
python -m pip install -r requirements.txt
python -m pytest -q tests
```

Tests use the small examples under `examples/` or temporary data.
