# AI Code Review VS Code extension

This is the complete, runnable VS Code defense demo. It combines the extension
imported from
[`nDusanN/ai-code-review-extension`](https://github.com/nDusanN/ai-code-review-extension)
at commit `da08ef85591e696b067534618e09ecef9cb4ba46` with the thesis
adapter, generated prediction schema, strict validation, diagnostics, and safe
summary rendering.

The extension is a product/demo boundary. It does not import the Python
research package at runtime, open private datasets or annotations, write
experiment results, or participate in scoring.

## Prerequisites

- Node.js 20.19 or newer (or 22.13 or newer)
- npm
- VS Code 1.120 or newer
- Ollama running locally
- an already-installed model, by default `qwen2.5-coder:7b`

The extension never downloads a model. Install one explicitly if needed:

```bash
ollama pull qwen2.5-coder:7b
ollama serve
```

## Install, build, and test

From the repository root:

```bash
cd apps/vscode-extension
npm ci
npm run check
```

`npm run check` verifies that the vendored JSON Schema is byte-identical to the
canonical research schema, compiles the extension to `out/`, lints TypeScript,
and runs the adapter unit tests.

The upstream VS Code Electron test harness is retained. Run it separately when
a graphical test host is available:

```bash
npm run test:vscode
```

## Run the extension

1. Open `apps/vscode-extension/` as the workspace in VS Code.
2. Press **F5** or select **Run Extension**.
3. In the Extension Development Host, open a Python file.
4. Select a complete function.
5. Run **AI Code Review** from the Command Palette.

The command sends only the selected source to Ollama, validates the response
against `review-prediction-v1`, publishes primary issues to the Problems panel,
and displays primary and non-scored quality findings in a script-free webview.
Invalid JSON, schema violations, line ranges outside the selection, redirects,
oversized responses, and non-local endpoints without explicit opt-in fail
closed.

## Configuration

These settings are machine-scoped so a checked-out workspace cannot silently
redirect source code:

| Setting | Default | Purpose |
|---|---|---|
| `aiCodeReview.endpoint` | `http://127.0.0.1:11434` | Ollama base URL |
| `aiCodeReview.model` | `qwen2.5-coder:7b` | Exact installed model tag |
| `aiCodeReview.allowNonLocalEndpoint` | `false` | Permit a remote endpoint with confirmation on every request |

The defensible demo configuration is the loopback default. Enabling a remote
endpoint changes the privacy boundary and is not equivalent to local inference.

## Directory map

| Path | Role |
|---|---|
| `src/extension.ts` | VS Code activation, selection handling, cancellation, transport, diagnostics, and webview lifecycle |
| `src/reviewAdapter.ts` | Versioned request, schema and semantic validation, derived view model, endpoint guard, and HTML escaping |
| `src/schemas/` | Vendored runtime schema checked against the root canonical schema |
| `src/test/` | Adapter unit tests and the retained upstream Extension Host smoke test |
| `.vscode/`, `.vscode-test.mjs` | F5 and upstream Electron test configuration |
| `scripts/check-schema.mjs` | Contract-drift guard |
| `docs/odluke-i-odbrana.md` | Product decisions and defense notes |
| `docs/upstream/` | Exact key upstream source/manifests retained for provenance |
| `IMPORTED_FROM_UPSTREAM.md` | Import manifest, attribution, adaptations, and licensing caveat |

## Contract boundary

The authoritative schema is generated from the Python Pydantic model:

```bash
python scripts/export_schemas.py --check
cd apps/vscode-extension && npm run schema:check
```

`quality_findings` remain visibly separate and never become primary
diagnostics. The verdict is derived from the validated primary issue list; an
empty list means only that the model reported no primary issue, not that the
selected program is proven correct.
