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
data/
data/dataset/README.md
data/dataset/DATASET_CARD.md
data/dataset/annotation-stages/README.md
data/dataset/reference/README.md
data/dataset/prompts/
data/dataset/summaries/README.md
data/dataset/internal/archive/README.md
```

The tracked top-level `data/` canonical package is approved for public sharing;
the nested `data/dataset/` paths listed above contribute documentation and
versioned prompt text only. This allowlist also contains source, public
synthetic examples, methodology, schemas, and tests. Review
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
apps/vscode-extension/node_modules/
apps/vscode-extension/out/
apps/vscode-extension/.vscode-test/
*.vsix
```

These paths may contain student source, model outputs, reviewer identities,
sample/task identifiers, credentials, local build artifacts, or material whose
redistribution rights are unresolved. `.gitignore` is a guardrail, not
authorization.

## Before sending

1. Start from a clean copy of tracked files, not the working directory.
2. Apply the allowlist above.
3. Inspect the resulting archive names and contents.
4. Confirm that only the approved tracked canonical package, rather than local
   ignored working copies, is included.
5. Add a final thesis PDF only after submission approval and a separate privacy
   review.

Authorization applies only to the committed canonical package. It does not
extend to calibration inputs, archived provenance, intermediate batches, or
other ignored working artifacts.
