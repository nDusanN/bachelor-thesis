"""Reference-annotation consolidation."""

from .consolidation import (
    ConsolidationError,
    ConsolidationSummary,
    consolidate_jsonl_files,
    consolidate_reference,
)

__all__ = [
    "ConsolidationError",
    "ConsolidationSummary",
    "consolidate_jsonl_files",
    "consolidate_reference",
]
