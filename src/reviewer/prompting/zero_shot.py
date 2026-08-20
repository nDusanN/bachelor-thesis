from pathlib import Path

PROMPTS_ROOT = Path(__file__).resolve().parents[3] / "prompts"
SYSTEM = (PROMPTS_ROOT / "system_prompt.txt").read_text(encoding="utf-8")


def build_zero_shot(preprocessed_code: str) -> tuple[str, str]:
    user = (
        "Review the following Python program. Return ONLY a JSON object matching "
        "the frozen schema described in the system message. No assignment "
        "specification is supplied, so report only specification-independent "
        "defects.\n\n"
        f"{preprocessed_code}"
    )
    return SYSTEM, user
