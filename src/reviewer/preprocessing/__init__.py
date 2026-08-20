from .raw import preprocess_raw
from .static_analysis import preprocess_static_analysis
from .context_reduction import preprocess_context_reduction

PREPROCESSORS = {
    "raw": preprocess_raw,
    "static_analysis": preprocess_static_analysis,
    "context_reduction": preprocess_context_reduction,
}
