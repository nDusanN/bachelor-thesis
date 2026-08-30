"""AST-based context reduction that preserves original source coordinates."""

from __future__ import annotations

import ast

from .raw import format_numbered_lines, preprocess_raw


CONTEXT_REDUCTION_VERSION = "ast-context-reduction-v1.0.0"


def _node_start(node: ast.AST) -> int:
    decorators = getattr(node, "decorator_list", [])
    return min([node.lineno, *(decorator.lineno for decorator in decorators)])


def retained_context_lines(code: str) -> list[int]:
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return list(range(1, len(code.splitlines()) + 1))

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
    return sorted(retained_lines)


def preprocess_context_reduction(code: str) -> str:
    retained_lines = retained_context_lines(code)
    if retained_lines == list(range(1, len(code.splitlines()) + 1)):
        return preprocess_raw(code)

    source_lines = code.splitlines()
    selected = [
        (line_number, source_lines[line_number - 1])
        for line_number in retained_lines
    ]
    return format_numbered_lines(selected)
