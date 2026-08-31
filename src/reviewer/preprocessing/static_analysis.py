"""Augment numbered source with deterministic AST and pylint evidence."""

from __future__ import annotations

import ast
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from .raw import preprocess_raw


STATIC_ANALYSIS_VERSION = "ast-pylint-v1.2.0"
MAX_PYLINT_WARNINGS = 30
PYLINT_CONFIG_PATH = (
    Path(__file__).resolve().parents[3] / "experiments" / "pylint-static.ini"
)


class StaticAnalysisError(RuntimeError):
    """Static analysis is part of the treatment and must not fail silently."""


def _ast_summary(code: str) -> str:
    try:
        tree = ast.parse(code)
    except SyntaxError as error:
        raise StaticAnalysisError(
            f"source is not syntax-valid at line {error.lineno}: {error.msg}"
        ) from error
    items: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            args = ", ".join(argument.arg for argument in node.args.args)
            items.append(f"- function `{node.name}({args})` at line {node.lineno}")
        elif isinstance(node, ast.ClassDef):
            items.append(f"- class `{node.name}` at line {node.lineno}")
    return "AST summary:\n" + ("\n".join(items) if items else "(no definitions)")


def _pylint_warnings(code: str) -> tuple[str, dict[str, object]]:
    with tempfile.NamedTemporaryFile(
        "w", suffix=".py", encoding="utf-8", delete=False
    ) as stream:
        stream.write(code)
        temporary_path = Path(stream.name)
    try:
        try:
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "pylint",
                    f"--rcfile={PYLINT_CONFIG_PATH}",
                    "--output-format=json",
                    "--disable=C,R",
                    str(temporary_path),
                ],
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as error:
            raise StaticAnalysisError(f"pylint execution failed: {error}") from error
        try:
            issues = json.loads(result.stdout)
        except json.JSONDecodeError as error:
            detail = result.stderr.strip() or result.stdout.strip() or "no output"
            raise StaticAnalysisError(
                f"pylint returned non-JSON output (exit {result.returncode}): {detail}"
            ) from error
        if not isinstance(issues, list):
            raise StaticAnalysisError("pylint JSON output must be an array")
        if result.returncode & 1 or any(
            isinstance(issue, dict)
            and isinstance(issue.get("message-id"), str)
            and issue["message-id"].startswith("F")
            for issue in issues
        ):
            raise StaticAnalysisError("pylint emitted a fatal analyzer diagnostic")
        if result.returncode & 32:
            detail = result.stderr.strip() or "pylint usage error"
            raise StaticAnalysisError(detail)

        normalized: list[tuple[int, int, str, str]] = []
        for index, issue in enumerate(issues, start=1):
            if not isinstance(issue, dict):
                raise StaticAnalysisError(f"pylint issue {index} is not an object")
            issue_path = issue.get("absolutePath", issue.get("path"))
            line = issue.get("line")
            symbol = issue.get("symbol")
            message = issue.get("message")
            if (
                not isinstance(issue_path, str)
                or not isinstance(line, int)
                or not isinstance(symbol, str)
                or not isinstance(message, str)
            ):
                raise StaticAnalysisError(
                    f"pylint issue {index} lacks path, line, symbol, or message"
                )
            resolved_issue_path = Path(issue_path)
            if not resolved_issue_path.is_absolute():
                resolved_issue_path = Path.cwd() / resolved_issue_path
            if resolved_issue_path.resolve() != temporary_path.resolve():
                raise StaticAnalysisError(
                    "pylint emitted a diagnostic for a non-source artifact: "
                    f"{issue_path}: [{symbol}] {message}"
                )
            column = issue.get("column", 0)
            if not isinstance(column, int):
                raise StaticAnalysisError(f"pylint issue {index} has invalid column")
            stable_message = message.replace(
                temporary_path.name,
                "review_input.py",
            ).replace(temporary_path.stem, "review_input")
            normalized.append(
                (line, column, symbol, " ".join(stable_message.split()))
            )

        rendered = [
            f"- line {line}: [{symbol}] {message}"
            for line, _column, symbol, message in sorted(normalized)
        ]

        included = rendered[:MAX_PYLINT_WARNINGS]
        omitted = len(rendered) - len(included)
        if omitted:
            included.append(f"- ... {omitted} additional warnings explicitly omitted")
        text = (
            "Pylint: no warnings"
            if not included
            else "Pylint warnings:\n" + "\n".join(included)
        )
        return text, {
            "pylint_exit_code": result.returncode,
            "pylint_warning_count": len(rendered),
            "pylint_warnings_included": min(len(rendered), MAX_PYLINT_WARNINGS),
            "analysis_truncated": omitted > 0,
            "analysis_omitted_count": omitted,
        }
    finally:
        temporary_path.unlink(missing_ok=True)


def preprocess_static_analysis_detailed(
    code: str,
) -> tuple[str, dict[str, object]]:
    pylint_text, metadata = _pylint_warnings(code)
    return (
        preprocess_raw(code) + "\n\n" + _ast_summary(code) + "\n\n" + pylint_text,
        metadata,
    )


def preprocess_static_analysis(code: str) -> str:
    return preprocess_static_analysis_detailed(code)[0]
