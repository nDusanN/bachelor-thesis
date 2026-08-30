"""Deterministic, versioned input preprocessing."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field

from .context_reduction import (
    CONTEXT_REDUCTION_VERSION,
    preprocess_context_reduction,
    retained_context_lines,
)
from .raw import RAW_PREPROCESSOR_VERSION, preprocess_raw
from .static_analysis import (
    STATIC_ANALYSIS_VERSION,
    preprocess_static_analysis_detailed,
)


class PreprocessingError(RuntimeError):
    """Raised when a configured preprocessor cannot produce a valid artifact."""


@dataclass(frozen=True)
class PreprocessResult:
    kind: str
    version: str
    text: str
    source_line_count: int
    source_char_count: int
    included_source_lines: tuple[int, ...]
    excluded_source_lines: tuple[int, ...]
    metadata: dict[str, object] = field(default_factory=dict)

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.text.encode("utf-8")).hexdigest()


PREPROCESSOR_VERSIONS = {
    "raw": RAW_PREPROCESSOR_VERSION,
    "static_analysis": STATIC_ANALYSIS_VERSION,
    "context_reduction": CONTEXT_REDUCTION_VERSION,
}


def preprocess_code(kind: str, code: str) -> PreprocessResult:
    source_lines = code.splitlines()
    all_lines = tuple(range(1, len(source_lines) + 1))
    if kind == "raw":
        return PreprocessResult(
            kind=kind,
            version=RAW_PREPROCESSOR_VERSION,
            text=preprocess_raw(code),
            source_line_count=len(source_lines),
            source_char_count=len(code),
            included_source_lines=all_lines,
            excluded_source_lines=(),
        )
    if kind == "static_analysis":
        text, metadata = preprocess_static_analysis_detailed(code)
        return PreprocessResult(
            kind=kind,
            version=STATIC_ANALYSIS_VERSION,
            text=text,
            source_line_count=len(source_lines),
            source_char_count=len(code),
            included_source_lines=all_lines,
            excluded_source_lines=(),
            metadata=metadata,
        )
    if kind == "context_reduction":
        retained = tuple(retained_context_lines(code))
        retained_set = set(retained)
        return PreprocessResult(
            kind=kind,
            version=CONTEXT_REDUCTION_VERSION,
            text=preprocess_context_reduction(code),
            source_line_count=len(source_lines),
            source_char_count=len(code),
            included_source_lines=retained,
            excluded_source_lines=tuple(
                line for line in all_lines if line not in retained_set
            ),
            metadata={
                "coordinate_preserving": True,
                "reduction_applied": len(retained) != len(all_lines),
            },
        )
    raise ValueError(f"unknown preprocessor: {kind!r}")


PREPROCESSORS = {
    "raw": preprocess_raw,
    "static_analysis": lambda code: preprocess_static_analysis_detailed(code)[0],
    "context_reduction": preprocess_context_reduction,
}


__all__ = [
    "PREPROCESSORS",
    "PREPROCESSOR_VERSIONS",
    "PreprocessResult",
    "PreprocessingError",
    "preprocess_code",
]
