from pathlib import Path

SYSTEM = Path("prompts/system_prompt.txt").read_text()


def build_zero_shot(preprocessed_code: str) -> tuple[str, str]:
    user = (
        "Review the following Python program. Return ONLY a JSON object matching "
        "the schema described in the system message.\n\n"
        f"{preprocessed_code}"
    )
    return SYSTEM, user
