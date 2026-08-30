# VS Code demo integration adapter

This directory is a small integration patch for the existing working prototype:
[`nDusanN/ai-code-review-extension`](https://github.com/nDusanN/ai-code-review-extension).
It is deliberately **not** a second VS Code extension or a publishable VSIX.

The adapter keeps only the thesis-relevant changes needed to align that
prototype with the current public contracts:

- build a versioned `/api/chat` request with the generated
  `review-prediction-v1` JSON Schema;
- strictly parse `issues` and separate non-scored `quality_findings`;
- derive the verdict and diagnostic DTOs deterministically;
- block accidental non-loopback endpoints and escape every model string placed
  in summary HTML.

No external prototype files, private datasets, annotations, frozen prompts, or
evaluation code are copied here.

## Validate the adapter

```bash
cd apps/vscode-extension
npm ci
npm run check
```

The small test suite covers only risky boundaries: malformed/schema-invalid
model output, out-of-scope lines, derived verdict/severity, Ollama envelope and
endpoint checks, and HTML injection.

## How to integrate it into the prototype

Use `src/reviewAdapter.ts` as the replacement boundary around the prototype's
existing command. The prototype remains responsible for VS Code command
registration, progress/cancellation, settings, HTTP transport, diagnostics, and
panel lifecycle.

### 1. Build the local Ollama request

Replace the free-form `/api/generate` payload with:

```ts
const scope = {
  startLine: editor.selection.start.line + 1,
  endLine: editor.selection.end.line + 1,
};

const request = buildOllamaChatRequest({
  endpoint: "http://127.0.0.1:11434",
  model: "qwen2.5-coder:7b",
  code: editor.document.getText(editor.selection),
  fileName: path.basename(editor.document.fileName),
  scope,
  temperature: 0,
});
```

Selections ending at column zero should exclude that final empty line before
calculating `endLine`. The adapter rejects a mismatch instead of guessing.

Send the returned request using the prototype's Axios dependency:

```ts
const response = await axios.post(request.url, request.body, {
  timeout: 120_000,
  signal: cancellationController.signal,
  maxRedirects: 0,
});
```

The existing command should expose a cancellable VS Code progress notification.
Do not log the selected code, prompt, raw response, or server-provided error
text.

### 2. Validate before displaying anything

```ts
const raw = extractOllamaChatContent(
  response.data as unknown,
  "qwen2.5-coder:7b",
);
const result = parseReviewResult(raw, scope);
const view = deriveReviewView(result);
```

Do not preserve the prototype's Markdown-fence cleanup or `N/A` fallbacks.
Invalid output must produce an actionable error and no success-shaped result.

The imported schema comes directly from
`schemas/review-prediction-v1.schema.json`, which is generated from the
authoritative Python Pydantic model. There is no Python runtime dependency:

```bash
python scripts/export_schemas.py --check
```

### 3. Publish only primary issues as diagnostics

Each `view.diagnostics` entry already has zero-based inclusive lines and a
mapped severity:

```ts
const range = new vscode.Range(
  item.startLine,
  0,
  item.endLine,
  editor.document.lineAt(item.endLine).text.length,
);
const diagnostic = new vscode.Diagnostic(
  range,
  `${item.message}\n\nSuggested remediation: ${item.suggestion}`,
  severityToVSCode(item.severity),
);
diagnostic.code = item.code;
```

Keep `view.qualityFindings` in the summary only. They are deliberately
non-scored and must not be presented as primary Problems entries. The adapter's
verdict is derived solely from `result.issues.length`.

### 4. Render the summary safely

Create the existing webview with scripts disabled and use a random nonce:

```ts
const panel = vscode.window.createWebviewPanel(
  "codeReview",
  "AI Code Review",
  vscode.ViewColumn.One,
  { enableScripts: false, localResourceRoots: [] },
);
panel.webview.html = renderSafeSummary(
  result,
  randomBytes(18).toString("base64"),
);
```

`renderSafeSummary` escapes all model-controlled fields and emits a restrictive
CSP. It does not claim that an empty issue list proves correctness.

## Endpoint and privacy integration checklist

The adapter permits loopback (`localhost`, `.localhost`, `127.0.0.0/8`, `::1`)
by default. If the prototype exposes endpoint/model settings:

1. Declare endpoint, model, and non-local opt-in as VS Code `machine`-scoped
   settings so a repository cannot redirect source through workspace settings.
2. Keep `allowNonLocalEndpoint` false by default.
3. If non-local use is enabled, require a modal confirmation for every
   source-bearing request and state that local-only privacy no longer applies.
4. Keep Axios redirects disabled, add a timeout and cancellation signal, and
   never pull models automatically.

For the thesis demo, the defensible default is the fixed loopback endpoint and
an already-installed local model.

## Research boundary

The prototype calls local Ollama directly for an interactive demonstration. It
does **not** call the experiment runner, load private references, write
predictions, or participate in scoring. It reuses only the public schema
artifact produced by the research backend.

The Python backend remains authoritative for prompts, controlled experiments,
provenance, references, and metrics. If a backend service API is added later,
the same adapter can validate its compact response, but that service is outside
this demo.

## Minimal manual demo

1. Run `ollama serve` and ensure the configured model is installed.
2. Start the existing prototype in an Extension Development Host.
3. Select a complete Python function and run **AI Code Review**.
4. Show primary diagnostics on original lines, the separately labelled quality
   section, the derived verdict, and the absence of unescaped HTML.
5. Stop Ollama or return malformed JSON once to show fail-closed behavior.

Do not promise a particular model finding; results depend on the installed
model and selected code.

## Deliberately omitted

- a new extension manifest, VSIX, marketplace metadata, icon, screenshots, or
  independent command shell;
- duplicate VS Code lifecycle/status/output infrastructure already present in
  the prototype;
- automatic fixes, repository-wide review, model downloads, telemetry, result
  persistence, or research-data integration;
- changes to the external prototype repository itself.

The architecture rationale and oral-defense cheat sheet are in
`docs/odluke-i-odbrana.md`.
