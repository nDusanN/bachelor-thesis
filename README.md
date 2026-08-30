# Local LLM Python Code Reviewer Benchmark

Bachelor's-thesis research platform for evaluating three local Ollama models as
reviewers of Python student programs. The repository contains code, schemas,
frozen prompts, experiment configuration, and methodology documentation. It
does **not** contain the private student corpus or generated private
annotations.

## Research design

The scored benchmark contains 200 unique, syntactically valid programs. A
separate 15-program calibration pool is selected from otherwise unused private
Drive submissions. SHA-256 disjointness is mandatory.

| Question | Comparison | Frozen controls |
|---|---|---|
| RQ1 | Three local models | raw input, zero-shot prompt |
| RQ2 | Zero-shot vs few-shot | same three models; examples only from calibration |
| RQ3 | Raw vs static-analysis-enhanced input | same three models and zero-shot prompt |
| Ablation | Full vs coordinate-preserving context reduction | one anchor model; context-stress samples |

This is not a 24-cell full factorial. Boilerplate reduction is a focused
ablation rather than a fourth research dimension.

## Schema boundaries

Three contracts are deliberately separate:

1. **Prediction:** compact model output with `issues` and non-scored
   `quality_findings`.
2. **Reference annotation:** rich internal issue records with stable IDs,
   subtype, verification, specification dependency, confidence, and complete
   Sol/Opus/adjudication provenance.
3. **VS Code view model:** diagnostics and a derived verdict for the product
   demo. It is never used as scientific ground truth.

The reference artifact is called an **LLM-assisted reference dataset**, not
purely human ground truth.

## VS Code demo adapter

The working VS Code prototype is maintained externally at
[`nDusanN/ai-code-review-extension`](https://github.com/nDusanN/ai-code-review-extension).
This repository contains only a minimal, framework-neutral adapter and contract
under [`apps/vscode-extension`](apps/vscode-extension/README.md), not a complete
duplicate extension client. The adapter aligns the external prototype with the
generated compact prediction schema, strict parsing, derived
diagnostics/verdict, endpoint checks, and safe summary escaping.

The adapter is a product/demo boundary only. It does not import Python at
runtime, read private datasets or annotations, modify frozen methodology, or
feed interactive output into research evaluation. Consequential decisions and
the defense cheat sheet are documented in Serbian Latin in
[`apps/vscode-extension/docs/odluke-i-odbrana.md`](apps/vscode-extension/docs/odluke-i-odbrana.md).

## Private data layout

These paths are ignored by Git:

```text
data/dataset/raw/samples.jsonl                  # 200 scored programs
data/dataset/calibration/samples.jsonl          # 15 disjoint programs
data/dataset/calibration/few_shot_examples.jsonl
data/dataset/annotations/*.jsonl                # stage outputs
data/dataset/adjudicated/*.jsonl                 # frozen references
experiments/results/*.jsonl                      # raw model outputs/candidates
```

Build both raw splits locally:

```bash
python scripts/dataset/build_raw_dataset.py \
  --legacy archive/legacy/malformed-dataset.txt \
  --drive-root "/private/path/to/drive-archive" \
  --output data/dataset/raw/samples.jsonl \
  --calibration-output data/dataset/calibration/samples.jsonl

python scripts/dataset/validate_jsonl.py \
  data/dataset/raw/samples.jsonl \
  --expected-count 200 \
  --disjoint-with data/dataset/calibration/samples.jsonl

python scripts/dataset/validate_jsonl.py \
  data/dataset/calibration/samples.jsonl \
  --expected-count 15 \
  --disjoint-with data/dataset/raw/samples.jsonl
```

Do not commit, publish, or send either split or generated annotations to an
external service.

## Architecture

```text
private sample + frozen reference
              |
              v
preprocessor -> frozen prompt -> local Ollama model
                                  |
                                  v
                       compact prediction schema
                                  |
                                  v
        deterministic category + location/symbol matcher
                    |                         |
                    v                         v
             final matches          ambiguous candidate pairs
                                             |
                                             v
                                recorded semantic adjudication
```

Maintainability findings bypass the primary evaluator. The product adapter
derives VS Code diagnostics and verdicts only after schema validation.

## Development commands

```bash
python -m pip install -r requirements.txt
python scripts/export_schemas.py --check
python -m pytest -q
```

Run a committed demo sample against a locally installed model:

```bash
python cli.py review data/samples/binary_search_buggy.py \
  --model qwen2.5-coder:7b --preprocess raw --prompt zero_shot
```

Run an experiment after private references are available:

```bash
python cli.py run experiments/configs/rq1_model_comparison.yaml
```

The runner never pulls a missing model implicitly; frozen model versions must
already be installed. Raw model output and ambiguous candidate pairs are
written to ignored JSONL so the later semantic adjudication stage is auditable.

## Methodology

- [Reference annotation protocol](docs/methodology/reference-annotation.md)
- [Post-pilot v1.1 freeze report](docs/methodology/calibration-freeze-v1.1.md)
- [Evaluation and experiment protocol](docs/methodology/evaluation.md)
- [Private dataset card](data/dataset/DATASET_CARD.md)

The calibration pilot must finish and freeze the guidelines/prompts before any
of the 200 benchmark programs are annotated.

## Thesis source

The tracked Markdown source of the thesis lives in [`thesis/`](thesis/README.md)
and is written in Serbian (Latin script). It is a working draft: stable sections
are written, while every pending measurement, hardware fact, figure and author
decision is an explicit placeholder. No experimental result is invented.

`thesis/vodic-kroz-odluke-i-odbranu.md` documents the rationale behind each major
methodological and product decision and is used to prepare the oral defence; it
is not part of the submitted text. Section 6.6 of the draft describes the product
boundary and points at [`apps/vscode-extension`](apps/vscode-extension/README.md)
as the integration adapter for the external prototype.
