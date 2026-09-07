# Mentor-safe sharing guide

## Safe tracked content

The following tracked paths are safe to send to the mentor for academic review:

```text
README.md
.env.example
requirements.txt
pytest.ini
cli.py
apps/
docs/
examples/
experiments/analysis-spec-v1.yaml
experiments/configs/
experiments/experiment-lock-v1.json
experiments/pylint-static.ini
experiments/views/
notebooks/
prompts/
schemas/
scripts/
src/
tests/
thesis/
data/README.md
data/dataset/README.md
data/dataset/DATASET_CARD.md
data/dataset/annotation-stages/README.md
data/dataset/reference/README.md
data/dataset/prompts/
data/dataset/summaries/README.md
data/dataset/internal/archive/README.md
```

This allowlist contains source, public synthetic examples, aggregate
publication outputs, methodology, schemas, tests, and thesis material. Review
`apps/vscode-extension/IMPORTED_FROM_UPSTREAM.md` before redistributing the
extension: the upstream source has no explicit license.

## Never include without explicit authorization

```text
.env
data/dataset/raw/
data/dataset/calibration/
data/dataset/token_census/
data/dataset/annotation-stages/
data/dataset/reference/
data/dataset/summaries/
data/dataset/internal/archive/
experiments/results/
thesis/build/
apps/vscode-extension/node_modules/
apps/vscode-extension/out/
apps/vscode-extension/.vscode-test/
*.vsix
archive/legacy/
```

These paths may contain student source, model outputs, reviewer identities,
sample/task identifiers, credentials, local build artifacts, or material whose
redistribution rights are unresolved. `.gitignore` is a guardrail, not
authorization.

## Before sending

1. Start from a clean copy of tracked files, not the working directory.
2. Apply the allowlist above.
3. Inspect the resulting archive names and contents.
4. Confirm that no private dataset sharing permission is being assumed.
5. Send generated DOCX/PDF only from a private output directory after
   `python cli.py check-thesis`.

The unresolved issue is authorization for the private student dataset. No
repository reorganization can convert de-identified student submissions into
redistributable data.
