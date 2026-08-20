# LLM-Based Code Review System for Python Programs

Bachelor's thesis experimental platform for reproducible evaluation of local
LLMs (via Ollama) on automated review of Python student assignments.

## Research scope

The core study compares three factors while keeping the dataset, decoding
parameters, output schema, and evaluation procedure fixed:

1. local model family,
2. zero-shot versus few-shot prompting,
3. raw code versus static-analysis-enhanced code.

Boilerplate reduction is retained as a bounded ablation if time permits. The
VS Code extension is a demo client, not the primary experimental platform.

## Dataset

The canonical raw corpus is `data/dataset/raw/samples.jsonl`. It is generated
from the recoverable legacy draft plus a deterministic, deduplicated sample of
the local Drive archive. The target size is 200 programs:

```bash
python scripts/dataset/build_raw_dataset.py \
  --legacy archive/legacy/malformed-dataset.txt \
  --drive-root "/Users/korisnik/Documents/RTI/Diplomski/drive-download-20260504T150613Z-3-001" \
  --output data/dataset/raw/samples.jsonl

python scripts/dataset/validate_jsonl.py data/dataset/raw/samples.jsonl
```

Raw student code and annotations are intentionally ignored by Git. See
`data/dataset/DATASET_CARD.md` before sharing any artifact.

---

## 1. System Architecture (minimum-complexity version)

```
                ┌──────────────────────────────────────────────────┐
                │                  Experiment Runner                │
                │           (src/reviewer/experiment.py)            │
                └───────────────┬──────────────────────────────────┘
                                │ iterates (sample × config)
                                ▼
┌─────────────────┐    ┌────────────────────┐    ┌──────────────────┐
│ Dataset Loader  │───▶│   Preprocessor     │───▶│  Prompt Builder  │
│  data/samples/  │    │  raw / static /    │    │  zero-shot /     │
│  + ground_truth │    │  context-reduced   │    │  few-shot        │
└─────────────────┘    └────────────────────┘    └────────┬─────────┘
                                                          │
                                                          ▼
                                              ┌────────────────────┐
                                              │   Ollama Client    │
                                              │  (HTTP /api/chat)  │
                                              └─────────┬──────────┘
                                                        │ JSON review
                                                        ▼
                                              ┌────────────────────┐
                                              │  Parser + Validator│
                                              │   (pydantic)       │
                                              └─────────┬──────────┘
                                                        ▼
                                              ┌────────────────────┐
                                              │     Evaluator      │
                                              │  vs ground truth   │
                                              └─────────┬──────────┘
                                                        ▼
                                              experiments/results/*.csv
                                                        │
                                                        ▼
                                              notebooks/analysis.ipynb
```

Five tiny modules, one config-driven runner, CSV output, Jupyter for analysis. That's the whole thesis backbone.

---

## 2. Folder structure

```
thesis-code-reviewer/
├── README.md
├── requirements.txt
├── .env.example
├── src/reviewer/
│   ├── __init__.py
│   ├── config.py              # Pydantic models for experiment configs
│   ├── ollama_client.py       # Thin HTTP wrapper around Ollama
│   ├── schema.py              # ReviewIssue / ReviewResult Pydantic models
│   ├── dataset.py             # Load samples + ground truth
│   ├── preprocessing/
│   │   ├── __init__.py
│   │   ├── raw.py             # passthrough
│   │   ├── static_analysis.py # AST summary + pylint warnings
│   │   └── context_reduction.py # remove boilerplate, keep relevant defs
│   ├── prompting/
│   │   ├── __init__.py
│   │   ├── zero_shot.py
│   │   └── few_shot.py
│   ├── reviewer.py            # one code+config -> ReviewResult
│   ├── evaluation/
│   │   ├── __init__.py
│   │   └── metrics.py         # precision/recall/F1, JSON validity, latency
│   └── experiment.py          # batch runner over (samples × configs)
├── prompts/
│   ├── system_prompt.txt
│   └── few_shot_examples/
│       ├── example_1.py
│       └── example_1_review.json
├── data/
│   ├── samples/               # student .py files
│   └── ground_truth/          # <sample>.json with expected issues
├── experiments/
│   ├── configs/               # YAML experiment configs
│   │   ├── exp1_zero_vs_few.yaml
│   │   ├── exp2_static_analysis.yaml
│   │   └── exp3_context_reduction.yaml
│   └── results/               # CSV outputs
├── notebooks/
│   └── analysis.ipynb         # plots + significance tests
├── tests/
│   └── test_schema.py
└── cli.py                     # python cli.py run experiments/configs/exp1...
```

---

## 3. Data flow

1. **Load** — `dataset.py` reads `data/samples/*.py` and matching `data/ground_truth/*.json`.
2. **Preprocess** — selected strategy turns code into a string (raw, raw+AST+lint, or reduced).
3. **Build prompt** — zero-shot or few-shot wraps the preprocessed code with the system prompt and JSON-output instruction.
4. **Call Ollama** — `/api/chat` with `format: "json"` to force valid JSON.
5. **Parse + validate** — Pydantic `ReviewResult`; invalid output counted as a failure metric.
6. **Evaluate** — match predicted issues against ground truth by (line range × issue_type) overlap, compute precision/recall/F1.
7. **Persist** — one CSV row per `(sample, config, model)` with metrics + raw output.

---

## 4. Where to run Ollama

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| **MacBook Air M2 (local)** | Free, zero setup, fast iteration, no network | 8–16 GB RAM caps you at ~7B Q4 models; 13B is painful | ✅ **Use for development + small models** |
| **University GPU machine** | Free, can run 13B–34B comfortably | Need SSH access, queue/quota, may be unstable | ✅ **Use for the heavy evaluation runs** if available |
| **Azure GPU VM** (e.g. NC4as_T4_v3) | Reliable, big models, reproducible | Burns $100 credit fast (~$0.50/h); setup overhead | ⚠️ **Fallback only** — use for a final reproducibility run, then shut down |

**Recommendation:** develop and run Experiment 1 entirely on the M2 with `qwen2.5-coder:7b` and `llama3.1:8b`. For 13B+ models, use the university GPU; if unavailable, spin up an Azure VM only for the final batch.

### How your laptop talks to a remote Ollama

Ollama exposes an HTTP API on port 11434. Two practical patterns:

**(a) SSH tunnel — recommended, secure, zero config on the server side:**
```bash
ssh -L 11434:localhost:11434 user@remote-host
# then on your Mac, OLLAMA_HOST=http://localhost:11434 just works
```

**(b) Expose Ollama publicly (only on Azure, with firewall):**
```bash
# on the VM
OLLAMA_HOST=0.0.0.0:11434 ollama serve
# on your Mac
export OLLAMA_HOST=http://<vm-public-ip>:11434
```
Add an Azure NSG rule restricting port 11434 to your IP only — Ollama has no auth.

Your code reads `OLLAMA_HOST` from `.env`, so switching between local / tunnel / Azure is a one-line change.

---

## 5. Evaluation pipeline & metrics

For each (sample, config, model) run:

| Metric | Definition | Why it matters |
|---|---|---|
| **Issue-level Precision** | TP / (TP + FP) | Are flagged bugs real? |
| **Issue-level Recall**    | TP / (TP + FN) | Are real bugs found? |
| **F1**                    | harmonic mean   | Headline number |
| **JSON validity rate**    | % of outputs parsing into the schema | Structural reliability |
| **Severity agreement**    | accuracy on severity label when TP | Calibration |
| **Latency (s)**           | per-sample wall clock | Practicality |
| **Tokens in/out**         | from Ollama response | Cost proxy |

**Matching rule** (simple and defensible): a predicted issue is a TP if its line range overlaps a ground-truth issue AND `issue_type` matches the GT category. Document this in the thesis; it's the standard simplification.

**Statistical comparison:** paired Wilcoxon signed-rank test on per-sample F1 across configs (same samples, different config = paired).

---

## 6. Recommended local models (all fit M2 with 16GB; 7B Q4 fits 8GB)

| Model | Size | Why |
|---|---|---|
| `qwen2.5-coder:7b` | 7B | Currently the strongest small open code model |
| `deepseek-coder-v2:16b` | 16B MoE | ~2.4B active params, runs surprisingly well on M2 |
| `codellama:7b-instruct` | 7B | Classic baseline, well-known in literature |
| `llama3.1:8b` | 8B | General model baseline — shows code-specialization gain |
| `phi3:medium` (14B) | 14B | Small but strong reasoner; good contrast point |

Pick **3 for the thesis**: `qwen2.5-coder:7b`, `codellama:7b-instruct`, `llama3.1:8b`. That's enough to make claims about code-specialized vs general, and across two families.

---

## 7. Two-month roadmap

| Week | Deliverable |
|---|---|
| 1 | Setup: repo, Ollama local, pull 3 models, end-to-end run on 1 sample |
| 2 | Build dataset: 30–50 student programs + ground-truth JSON (label yourself or with TA) |
| 3 | Implement raw + static-analysis + context-reduction preprocessors |
| 4 | Implement zero-shot + few-shot prompts; freeze prompts |
| 5 | Run **Experiment 1** (zero vs few-shot) across 3 models, analyze |
| 6 | Run **Experiment 2** (static-analysis enhanced input) |
| 7 | Run **Experiment 3** (context reduction) |
| 8 | Write thesis chapters, notebooks, final plots; optional VSCode extension demo |

---

## 8. Quick start

```bash
# 1. Install Ollama (macOS): https://ollama.com
ollama pull qwen2.5-coder:7b
ollama pull codellama:7b-instruct
ollama pull llama3.1:8b

# 2. Python env
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 3. Configure
cp .env.example .env

# 4. Smoke test
python cli.py review data/samples/binary_search_buggy.py \
  --model qwen2.5-coder:7b --preprocess raw --prompt zero_shot

# 5. Run an experiment
python cli.py run experiments/configs/exp1_zero_vs_few.yaml

# 6. Analyze
jupyter notebook notebooks/analysis.ipynb
```

---

## 9. VSCode extension (optional extension, week 8+)

The simplest path: a TypeScript extension that on a command runs `python cli.py review ${file}` and renders the JSON as diagnostics in the Problems panel. The Python side stays unchanged — the extension is a thin CLI wrapper.
