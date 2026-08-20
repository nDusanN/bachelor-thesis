"""Keep only function/class definitions; drop top-level boilerplate, prints, __main__ guards, imports of unused modules. Simple AST-based slimming."""
from __future__ import annotations
import ast
from .raw import preprocess_raw


def preprocess_context_reduction(code: str) -> str:
    try:
        tree = ast.parse(code)
    except SyntaxError:
        # Can't reduce broken code — fall back to raw.
        return preprocess_raw(code)

    kept_nodes = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            kept_nodes.append(node)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            kept_nodes.append(node)
        elif isinstance(node, ast.Assign) and all(
            isinstance(t, ast.Name) and t.id.isupper() for t in node.targets
        ):
            # Keep module-level constants (UPPER_CASE)
            kept_nodes.append(node)
        # Drop: top-level prints, demo calls, `if __name__ == "__main__":` blocks.

    reduced = ast.Module(body=kept_nodes, type_ignores=[])
    try:
        reduced_src = ast.unparse(reduced)
    except Exception:
        return preprocess_raw(code)
    return preprocess_raw(reduced_src)
