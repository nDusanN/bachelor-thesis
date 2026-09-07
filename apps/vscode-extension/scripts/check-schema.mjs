import { readFile } from "node:fs/promises";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const extensionRoot = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const canonicalPath = resolve(
  extensionRoot,
  "..",
  "..",
  "schemas",
  "review-prediction-v1.schema.json",
);
const vendoredPath = resolve(
  extensionRoot,
  "src",
  "schemas",
  "review-prediction-v1.schema.json",
);

const [canonical, vendored] = await Promise.all([
  readFile(canonicalPath, "utf8"),
  readFile(vendoredPath, "utf8"),
]);

if (canonical !== vendored) {
  throw new Error(
    "The VS Code schema snapshot differs from schemas/review-prediction-v1.schema.json. Regenerate the canonical schema and copy it into apps/vscode-extension/src/schemas/.",
  );
}

console.log("VS Code schema snapshot matches the canonical research contract.");
