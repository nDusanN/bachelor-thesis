import { describe, expect, it } from "vitest";

import {
  buildOllamaChatRequest,
  deriveReviewView,
  escapeHtml,
  extractOllamaChatContent,
  parseReviewResult,
  renderSafeSummary,
  REVIEW_SCHEMA,
  validateEndpoint,
  type ReviewResult,
} from "../src/reviewAdapter";

function result(): ReviewResult {
  return {
    schema_version: "review-prediction-v1.0.0",
    issues: [
      {
        issue_type: "runtime",
        severity: "high",
        line_start: 10,
        line_end: 10,
        description: "Empty input causes division by zero.",
        evidence: "The divisor uses len(items) without an empty guard.",
        trigger: "items is empty",
        suggestion: "Handle empty input before dividing.",
      },
    ],
    quality_findings: [
      {
        finding_type: "dead_code",
        line_start: 11,
        line_end: 11,
        description: "This statement is unreachable.",
        evidence: "The preceding statement always returns from the function.",
        suggestion: "Remove the unreachable statement.",
      },
    ],
  };
}

describe("compact review adapter", () => {
  it("strictly parses v1 and rejects malformed or out-of-scope output", () => {
    expect(parseReviewResult(JSON.stringify(result()), {
      startLine: 10,
      endLine: 11,
    })).toEqual(result());
    expect(() => parseReviewResult("```json\n{}\n```", {
      startLine: 1,
      endLine: 1,
    })).toThrow(/invalid JSON/);
    expect(() =>
      parseReviewResult(
        JSON.stringify({ ...result(), final_verdict: "pass" }),
        { startLine: 10, endLine: 11 },
      ),
    ).toThrow(/additional properties/);
    expect(() =>
      parseReviewResult(JSON.stringify(result()), {
        startLine: 1,
        endLine: 9,
      }),
    ).toThrow(/outside reviewed lines/);

    const whitespace = result();
    whitespace.issues[0]!.description = "     ";
    expect(() =>
      parseReviewResult(JSON.stringify(whitespace), {
        startLine: 10,
        endLine: 11,
      }),
    ).toThrow(/non-whitespace/);
  });

  it("derives diagnostics and verdict while keeping quality separate", () => {
    const view = deriveReviewView(result());

    expect(view.verdict).toBe("primary_issues_found");
    expect(view.diagnostics[0]).toMatchObject({
      code: "runtime",
      severity: "error",
      startLine: 9,
      endLine: 9,
    });
    expect(view.qualityFindings).toHaveLength(1);

    const qualityOnly = result();
    qualityOnly.issues = [];
    expect(deriveReviewView(qualityOnly).verdict).toBe("no_primary_issues");
  });

  it("builds schema-constrained local Ollama chat requests", () => {
    const request = buildOllamaChatRequest({
      endpoint: "http://127.0.0.1:11434",
      model: "qwen2.5-coder:7b",
      code: "first()\nsecond()",
      fileName: "sample.py",
      scope: { startLine: 10, endLine: 11 },
    });

    expect(request.url).toBe("http://127.0.0.1:11434/api/chat");
    expect(request.body).toMatchObject({
      model: "qwen2.5-coder:7b",
      format: REVIEW_SCHEMA,
      stream: false,
      options: { temperature: 0 },
    });
    expect(JSON.stringify(request.body)).toContain("10 | first()");
    expect(() =>
      validateEndpoint("https://ollama.example.com", false),
    ).toThrow(/Non-loopback/);
  });

  it("validates the Ollama envelope before parsing model content", () => {
    expect(
      extractOllamaChatContent(
        {
          model: "qwen2.5-coder:7b",
          message: { content: "{}" },
          done: true,
        },
        "qwen2.5-coder:7b",
      ),
    ).toBe("{}");
    expect(() =>
      extractOllamaChatContent(
        {
          model: "other:latest",
          message: { content: "{}" },
          done: true,
        },
        "qwen2.5-coder:7b",
      ),
    ).toThrow(/different model/);
  });

  it("escapes all model fields in a script-free summary", () => {
    const malicious = result();
    malicious.issues[0]!.description =
      `<script>globalThis.pwned = true</script>`;
    malicious.quality_findings[0]!.evidence =
      `<img src=x onerror="alert(1)">`;
    const html = renderSafeSummary(
      malicious,
      "0123456789abcdef01234567",
    );

    expect(escapeHtml(`&<>"'`)).toBe("&amp;&lt;&gt;&quot;&#39;");
    expect(html).toContain("default-src 'none'");
    expect(html).not.toContain("<script>");
    expect(html).not.toContain("<img");
    expect(html).toContain("&lt;script&gt;");
    expect(html).toContain("&lt;img");
  });
});
