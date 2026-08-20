"""Augment source with an AST summary and pylint warnings."""
from __future__ import annotations
import ast
import json
import subprocess
import tempfile
from pathlib import Path
from .raw import preprocess_raw


def _ast_summary(code: str) -> str:
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return f"AST: SyntaxError at line {e.lineno}: {e.msg}"
    items = []
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            args = ", ".join(a.arg for a in node.args.args)
            items.append(f"- function `{node.name}({args})` at line {node.lineno}")
        elif isinstance(node, ast.ClassDef):
            items.append(f"- class `{node.name}` at line {node.lineno}")
    return "AST summary:\n" + ("\n".join(items) if items else "(no top-level defs)")


def _pylint_warnings(code: str) -> str:
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code)
        tmp = f.name
    try:
        res = subprocess.run(
            ["pylint", "--output-format=json", "--disable=C,R", tmp],
            capture_output=True, text=True, timeout=60,
        )
        try:
            issues = json.loads(res.stdout or "[]")
        except json.JSONDecodeError:
            return "Pylint: (no parseable output)"
        if not issues:
            return "Pylint: no warnings"
        out = ["Pylint warnings:"]
        for it in issues[:30]:
            out.append(f"- line {it.get('line')}: [{it.get('symbol')}] {it.get('message')}")
        return "\n".join(out)
    except (OSError, subprocess.SubprocessError) as error:
        return f"Pylint: (failed: {error})"
    finally:
        Path(tmp).unlink(missing_ok=True)


def preprocess_static_analysis(code: str) -> str:
    return (
        preprocess_raw(code)
        + "\n\n" + _ast_summary(code)
        + "\n\n" + _pylint_warnings(code)
    )
