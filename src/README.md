# Research backend source

`src/reviewer/` is the authoritative Python research backend. It owns dataset
validation, preprocessing, prompting, Ollama interaction, experiment
orchestration, evaluation, statistics, publication generation, and thesis
document assembly.

Run from the repository root:

```bash
python -m pip install -r requirements.txt
python cli.py run experiments/configs/smoke.yaml --dry-run
python -m pytest -q
```

The backend does not import or launch the VS Code extension. The two components
share only generated public schema contracts.
