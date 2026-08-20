from __future__ import annotations

from collections.abc import Iterable


def format_numbered_lines(lines: Iterable[tuple[int, str]]) -> str:
    numbered = "\n".join(f"{line_number:4d}| {line}" for line_number, line in lines)
    return f"```python\n{numbered}\n```"


def preprocess_raw(code: str) -> str:
    """Baseline: pass the source through verbatim with original line numbers."""

    return format_numbered_lines(enumerate(code.splitlines(), start=1))
