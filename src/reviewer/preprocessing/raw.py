def preprocess_raw(code: str) -> str:
    """Baseline: pass the source through verbatim with line numbers."""
    lines = code.splitlines()
    numbered = "\n".join(f"{i+1:4d}| {line}" for i, line in enumerate(lines))
    return f"```python\n{numbered}\n```"
