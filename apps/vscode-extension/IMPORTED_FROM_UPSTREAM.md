# Upstream import and attribution

## Source

- Repository: <https://github.com/nDusanN/ai-code-review-extension>
- Imported branch: `main`
- Imported commit: `da08ef85591e696b067534618e09ecef9cb4ba46`
- Commit tree: `7b55866e5fb845e4afdf158b68f6cbc784966f34`
- Import date: 2026-09-07
- Original project version: `0.0.1`

The imported repository was public, was not a fork, and had three commits at
the time of import. No tag or release existed, so the full commit hash is the
provenance anchor.

## Complete upstream manifest

Every tracked upstream path was imported or retained in the adapted package:

```text
.gitignore
.vscode-test.mjs
.vscode/extensions.json
.vscode/launch.json
.vscode/settings.json
.vscode/tasks.json
.vscodeignore
CHANGELOG.md
README.md
eslint.config.mjs
package-lock.json
package.json
src/extension.ts
src/test/extension.test.ts
tsconfig.json
vsc-extension-quickstart.md
```

The live package keeps the VS Code scaffold/configuration. Exact copies of the
upstream README, package manifests, TypeScript configuration, command source,
sample test, changelog, quickstart, test config, and packaging ignore file are
also preserved under `docs/upstream/`. The live `src/extension.ts`,
`package.json`, `package-lock.json`, `tsconfig.json`, and README were adapted so
the extension builds and runs as the thesis demo.

## Adaptations in this repository

- replaced the hard-coded `/api/generate` prompt and untyped renderer with the
  thesis `review-prediction-v1` `/api/chat` adapter;
- added runtime JSON Schema and semantic line-range validation;
- derived verdict and VS Code diagnostics deterministically;
- separated non-scored quality findings from primary issues;
- escaped model-controlled HTML and added a restrictive webview CSP;
- added loopback-only defaults, machine-scoped settings, redirect blocking,
  timeout, cancellation, response-size cap, and per-request remote warning;
- added schema-drift, TypeScript, lint, and unit-test checks;
- retained the upstream F5 and VS Code Electron test workflow.

The Python research backend remains independent. No private dataset, private
annotation, frozen experiment result, or student code is bundled in the
extension.

## License status

The upstream repository contained no `LICENSE`, `COPYING`, `NOTICE`, author,
publisher, or package license metadata at the pinned commit. Public visibility
alone is not a reuse license. This import therefore preserves attribution and
is suitable only where the repository owner has authority or explicit
permission to reuse the code. Do not publish a VSIX or redistribute this
source to third parties until the owner adds a license or records permission.

This unresolved licensing point is separate from the private-dataset boundary:
neither one grants permission for the other.
