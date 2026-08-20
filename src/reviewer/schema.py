"""Compatibility imports for the migrated, explicitly separated schemas.

New code should import from ``reviewer.schemas`` or its prediction, reference,
and product submodules. ``GroundTruth`` remains as an alias so callers migrate
without a second loader format; it now means a frozen reference annotation.
"""

from .schemas import (  # noqa: F401
    IssueCategory,
    IssueSubtype,
    ReviewIssue,
    ReviewResult,
    Severity,
    SourceLocation,
)
from .schemas.reference import PrimaryIssue as GroundTruthIssue
from .schemas.reference import ReferenceAnnotation as GroundTruth

__all__ = [
    "GroundTruth",
    "GroundTruthIssue",
    "IssueCategory",
    "IssueSubtype",
    "ReviewIssue",
    "ReviewResult",
    "Severity",
    "SourceLocation",
]
