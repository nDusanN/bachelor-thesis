# Defense-ready reorganization manifest

This manifest records the uncommitted reorganization performed on 2026-09-07.
No source, data, thesis, or generated publication artifact was deleted.

## Final structure

```text
.
├── README.md                         repository entry point and run commands
├── cli.py                            research-backend CLI
├── requirements.txt                 pinned Python dependencies
├── pytest.ini                        Python test configuration
├── .env.example                     non-secret environment template
├── apps/
│   └── vscode-extension/             complete imported and adapted demo
├── archive/
│   └── legacy/                       ignored retention boundary
├── data/
│   └── dataset/
│       ├── raw/                      private 200-sample benchmark
│       ├── calibration/              private 15-sample calibration split
│       ├── annotation-stages/        canonical merged stage JSONL by split
│       ├── reference/                final reference + summary by split
│       ├── prompts/                  pilot v1.0 and frozen v1.1 annotation prompts
│       ├── summaries/                optional canonical stage summaries
│       ├── token_census/             private token eligibility census
│       └── internal/archive/         non-canonical batches and provenance
├── docs/
│   ├── methodology/                  frozen scientific protocols
│   └── template/                     official thesis template
├── examples/
│   ├── python-samples/               public synthetic Python fixtures
│   ├── reference-annotations/        public synthetic references
│   └── predictions/                  public contract examples
├── experiments/
│   ├── configs/                      experiment configurations
│   ├── results/                      ignored private outputs
│   └── views/                        frozen analysis views
├── notebooks/                        exploratory analysis
├── prompts/                          versioned research prompts
├── schemas/                          generated public contracts
├── scripts/
│   ├── azure/                        legacy Azure operations
│   ├── dataset/                      private dataset operations
│   └── runpod/                       controlled RunPod operations
├── src/
│   └── reviewer/                     authoritative research backend
├── tests/                            Python backend tests
└── thesis/
    ├── generated/                    public aggregate tables and figures
    └── prilozi/                      thesis working appendices
```

Every top-level directory has a README or is described by its parent README.
Existing domain-specific documentation remains in place.

The private payloads were not materialized in this worktree. The canonical
dataset directories, path contracts, ignore rules, and migration tool were
added here; `scripts/dataset/reorganize_private_dataset.py` performs verified
atomic moves on the machine where those private files exist.

## Moved files

Public fixtures were moved out of the private `data/` boundary:

```text
data/samples/binary_search_buggy.py
  -> examples/python-samples/binary_search_buggy.py
data/samples/factorial_buggy.py
  -> examples/python-samples/factorial_buggy.py
data/samples/list_dedup_clean.py
  -> examples/python-samples/list_dedup_clean.py
data/reference_annotations/binary_search_buggy.json
  -> examples/reference-annotations/binary_search_buggy.json
data/reference_annotations/factorial_buggy.json
  -> examples/reference-annotations/factorial_buggy.json
data/reference_annotations/list_dedup_clean.json
  -> examples/reference-annotations/list_dedup_clean.json
apps/vscode-extension/test/reviewAdapter.test.ts
  -> apps/vscode-extension/src/test/reviewAdapter.test.ts
prompts/reference/teacher_v1_0.txt
  -> data/dataset/prompts/pilot-v1.0/teacher_v1_0.txt
prompts/reference/critic_v1_0.txt
  -> data/dataset/prompts/pilot-v1.0/critic_v1_0.txt
prompts/reference/adjudicator_v1_0.txt
  -> data/dataset/prompts/pilot-v1.0/adjudicator_v1_0.txt
prompts/reference/teacher_v1_1.txt
  -> data/dataset/prompts/frozen-v1.1/teacher_v1_1.txt
prompts/reference/critic_v1_1.txt
  -> data/dataset/prompts/frozen-v1.1/critic_v1_1.txt
prompts/reference/adjudicator_v1_1.txt
  -> data/dataset/prompts/frozen-v1.1/adjudicator_v1_1.txt
```

All code, tests, configs, and thesis references were updated to these paths.

## Added repository documentation

```text
apps/README.md
archive/README.md
data/README.md
docs/README.md
docs/mentor-sharing.md
docs/reorganization-manifest.md
examples/README.md
experiments/README.md
notebooks/README.md
prompts/README.md
schemas/README.md
scripts/README.md
src/README.md
tests/README.md
```

## Complete extension import

Imported from `nDusanN/ai-code-review-extension` commit
`da08ef85591e696b067534618e09ecef9cb4ba46`:

```text
apps/vscode-extension/.gitignore
apps/vscode-extension/.vscode-test.mjs
apps/vscode-extension/.vscode/extensions.json
apps/vscode-extension/.vscode/launch.json
apps/vscode-extension/.vscode/settings.json
apps/vscode-extension/.vscode/tasks.json
apps/vscode-extension/.vscodeignore
apps/vscode-extension/CHANGELOG.md
apps/vscode-extension/eslint.config.mjs
apps/vscode-extension/package-lock.json
apps/vscode-extension/package.json
apps/vscode-extension/src/extension.ts
apps/vscode-extension/src/test/upstream-extension.test.ts
apps/vscode-extension/tsconfig.json
apps/vscode-extension/vsc-extension-quickstart.md
```

The live manifest, lockfile, command source, TypeScript configuration, and
README were adapted for the thesis contract. Exact upstream snapshots were
added under:

```text
apps/vscode-extension/docs/upstream/.vscode-test.mjs
apps/vscode-extension/docs/upstream/.vscodeignore
apps/vscode-extension/docs/upstream/CHANGELOG.md
apps/vscode-extension/docs/upstream/README.md
apps/vscode-extension/docs/upstream/eslint.config.mjs
apps/vscode-extension/docs/upstream/extension.test.ts
apps/vscode-extension/docs/upstream/extension.ts
apps/vscode-extension/docs/upstream/package-lock.json
apps/vscode-extension/docs/upstream/package.json
apps/vscode-extension/docs/upstream/tsconfig.json
apps/vscode-extension/docs/upstream/vsc-extension-quickstart.md
```

Integration-specific additions:

```text
apps/vscode-extension/IMPORTED_FROM_UPSTREAM.md
apps/vscode-extension/scripts/check-schema.mjs
apps/vscode-extension/src/reviewAdapter.ts
apps/vscode-extension/src/schemas/review-prediction-v1.schema.json
apps/vscode-extension/src/test/reviewAdapter.test.ts
```

## Preserved boundaries and unresolved items

- Private dataset, calibration, token-census, annotation, adjudication, and
  human-audit payloads remain ignored under `data/dataset/`.
- Raw experiment output remains ignored under `experiments/results/`.
- Thesis source and all existing aggregate publication artifacts remain
  tracked.
- The private student dataset cannot be sent to the mentor without explicit
  authorization; de-identification alone does not grant redistribution rights.
- The imported upstream extension has no explicit license at the pinned
  commit. Attribution is preserved, but VSIX publication or third-party source
  redistribution should wait for a license or written permission.
- The frozen experiment lock intentionally retains unresolved runtime/model
  fields and the private token-census hash until those inputs are available.
