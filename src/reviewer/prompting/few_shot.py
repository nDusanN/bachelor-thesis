from pathlib import Path

SYSTEM = Path("prompts/system_prompt.txt").read_text()
EXAMPLES_DIR = Path("prompts/few_shot_examples")


def _load_examples() -> str:
    blocks = []
    for code_path in sorted(EXAMPLES_DIR.glob("*.py")):
        review_path = code_path.with_suffix(".json").with_stem(code_path.stem + "_review")
        # Naming: example_1.py + example_1_review.json
        review_path = EXAMPLES_DIR / f"{code_path.stem}_review.json"
        if not review_path.exists():
            continue
        blocks.append(
            f"### Example\nInput:\n```python\n{code_path.read_text()}\n```\n"
            f"Output:\n{review_path.read_text()}\n"
        )
    return "\n".join(blocks)


def build_few_shot(preprocessed_code: str) -> tuple[str, str]:
    examples = _load_examples()
    user = (
        "Here are examples of high-quality code reviews:\n\n"
        f"{examples}\n\n"
        "### Now review this program. Return ONLY the JSON object.\n\n"
        f"{preprocessed_code}"
    )
    return SYSTEM, user
