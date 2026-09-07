import axios from "axios";
import { randomBytes } from "node:crypto";
import * as vscode from "vscode";

import {
  buildOllamaChatRequest,
  deriveReviewView,
  extractOllamaChatContent,
  parseReviewResult,
  renderSafeSummary,
  ReviewAdapterError,
  type DiagnosticRecord,
  type ReviewScope,
} from "./reviewAdapter";

const diagnosticCollection =
  vscode.languages.createDiagnosticCollection("ai-code-review");
const reviewGenerations = new Map<string, number>();
let nextReviewGeneration = 0;

function beginReview(document: vscode.TextDocument): {
  documentVersion: number;
  generation: number;
  key: string;
} {
  const key = document.uri.toString();
  const generation = ++nextReviewGeneration;
  reviewGenerations.set(key, generation);
  diagnosticCollection.delete(document.uri);
  return { documentVersion: document.version, generation, key };
}

function isCurrentReview(
  document: vscode.TextDocument,
  review: ReturnType<typeof beginReview>,
): boolean {
  return (
    document.version === review.documentVersion &&
    reviewGenerations.get(review.key) === review.generation
  );
}

function selectedSource(editor: vscode.TextEditor): {
  code: string;
  scope: ReviewScope;
} {
  const selection = editor.selection;
  let end = selection.end;
  if (end.character === 0 && end.line > selection.start.line) {
    end = editor.document.lineAt(end.line - 1).range.end;
  }
  const range = new vscode.Range(selection.start, end);
  return {
    code: editor.document.getText(range),
    scope: {
      startLine: range.start.line + 1,
      endLine: range.end.line + 1,
    },
  };
}

function vscodeSeverity(
  severity: DiagnosticRecord["severity"],
): vscode.DiagnosticSeverity {
  switch (severity) {
    case "error":
      return vscode.DiagnosticSeverity.Error;
    case "warning":
      return vscode.DiagnosticSeverity.Warning;
    case "information":
      return vscode.DiagnosticSeverity.Information;
  }
}

function publishDiagnostics(
  document: vscode.TextDocument,
  records: DiagnosticRecord[],
): void {
  const diagnostics = records.map((record) => {
    const diagnostic = new vscode.Diagnostic(
      new vscode.Range(
        record.startLine,
        0,
        record.endLine,
        document.lineAt(record.endLine).text.length,
      ),
      `${record.message}\n\nSuggested remediation: ${record.suggestion}`,
      vscodeSeverity(record.severity),
    );
    diagnostic.code = record.code;
    diagnostic.source = "AI Code Review";
    return diagnostic;
  });
  diagnosticCollection.set(document.uri, diagnostics);
}

async function confirmNonLocalTransfer(): Promise<boolean> {
  const answer = await vscode.window.showWarningMessage(
    "The configured Ollama endpoint may be non-local. Selected source code will leave this machine.",
    { modal: true },
    "Send selected code",
  );
  return answer === "Send selected code";
}

export function activate(context: vscode.ExtensionContext): void {
  const disposable = vscode.commands.registerCommand(
    "ai-code-review.reviewCode",
    async () => {
      const editor = vscode.window.activeTextEditor;
      if (!editor) {
        await vscode.window.showErrorMessage("No active editor.");
        return;
      }
      if (editor.document.languageId !== "python") {
        await vscode.window.showErrorMessage(
          "AI Code Review currently supports Python selections only.",
        );
        return;
      }

      const { code, scope } = selectedSource(editor);
      if (code.trim() === "") {
        await vscode.window.showErrorMessage(
          "Select non-empty Python code first.",
        );
        return;
      }

      const configuration = vscode.workspace.getConfiguration("aiCodeReview");
      const endpoint = configuration.get<string>(
        "endpoint",
        "http://127.0.0.1:11434",
      );
      const model = configuration.get<string>(
        "model",
        "qwen2.5-coder:7b",
      );
      const allowNonLocalEndpoint = configuration.get<boolean>(
        "allowNonLocalEndpoint",
        false,
      );
      const review = beginReview(editor.document);

      try {
        const request = buildOllamaChatRequest({
          endpoint,
          model,
          code,
          fileName: "selected.py",
          scope,
          allowNonLocalEndpoint,
        });
        if (allowNonLocalEndpoint && !(await confirmNonLocalTransfer())) {
          return;
        }

        const envelope = await vscode.window.withProgress(
          {
            location: vscode.ProgressLocation.Notification,
            title: "Reviewing selected Python code with Ollama",
            cancellable: true,
          },
          async (_progress, token): Promise<unknown> => {
            const controller = new AbortController();
            const cancellation = token.onCancellationRequested(() => {
              controller.abort();
            });
            try {
              const response = await axios.post(request.url, request.body, {
                timeout: 120_000,
                signal: controller.signal,
                maxRedirects: 0,
                maxContentLength: 1_000_000,
                proxy: false,
              });
              return response.data as unknown;
            } finally {
              cancellation.dispose();
            }
          },
        );

        const result = parseReviewResult(
          extractOllamaChatContent(envelope, model),
          scope,
        );
        if (!isCurrentReview(editor.document, review)) {
          await vscode.window.showInformationMessage(
            "Review result discarded because the document changed or a newer review started.",
          );
          return;
        }
        publishDiagnostics(
          editor.document,
          deriveReviewView(result).diagnostics,
        );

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
      } catch (error) {
        if (!isCurrentReview(editor.document, review)) {
          return;
        }
        diagnosticCollection.delete(editor.document.uri);
        if (axios.isCancel(error)) {
          await vscode.window.showInformationMessage(
            "AI code review cancelled.",
          );
        } else if (error instanceof ReviewAdapterError) {
          await vscode.window.showErrorMessage(error.message);
        } else {
          await vscode.window.showErrorMessage(
            "Ollama request failed. Check the local service and configured model.",
          );
        }
      }
    },
  );

  const documentChanges = vscode.workspace.onDidChangeTextDocument(
    ({ document }) => {
      const key = document.uri.toString();
      if (
        diagnosticCollection.get(document.uri) !== undefined ||
        reviewGenerations.has(key)
      ) {
        diagnosticCollection.delete(document.uri);
        reviewGenerations.set(key, ++nextReviewGeneration);
      }
    },
  );
  const documentCloses = vscode.workspace.onDidCloseTextDocument((document) => {
    diagnosticCollection.delete(document.uri);
    reviewGenerations.delete(document.uri.toString());
  });

  context.subscriptions.push(
    disposable,
    documentChanges,
    documentCloses,
    diagnosticCollection,
  );
}

export function deactivate(): void {
  diagnosticCollection.clear();
}
