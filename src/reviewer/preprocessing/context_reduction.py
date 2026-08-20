"""AST-based context reduction that preserves original source coordinates."""

from __future__ import annotations

import ast

from .raw import format_numbered_lines, preprocess_raw


def _node_start(node: ast.AST) -> int:
    decorators = getattr(node, "decorator_list", [])
    return min([node.lineno, *(decorator.lineno for decorator in decorators)])


def preprocess_context_reduction(code: str) -> str:
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return preprocess_raw(code)

    retained_lines: set[int] = set()
    for node in tree.body:
        keep = isinstance(
            node,
            (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Import, ast.ImportFrom),
        )
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = (
                node.targets
                if isinstance(node, ast.Assign)
                else [node.target]
            )
            keep = all(
                isinstance(target, ast.Name) and target.id.isupper()
                for target in targets
            )
        if keep:
            retained_lines.update(range(_node_start(node), node.end_lineno + 1))

    source_lines = code.splitlines()
    selected = [
        (line_number, source_lines[line_number - 1])
        for line_number in sorted(retained_lines)
    ]
    return format_numbered_lines(selected)
