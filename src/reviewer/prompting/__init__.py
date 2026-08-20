from .zero_shot import build_zero_shot
from .few_shot import build_few_shot

PROMPT_BUILDERS = {
    "zero_shot": build_zero_shot,
    "few_shot": build_few_shot,
}
