from __future__ import annotations

import pytest

from src.reviewer.publication import _markdown_table, _safe_rows


def test_publication_tables_reject_private_identifiers():
    with pytest.raises(ValueError, match="private"):
        _safe_rows({"unsafe": [{"sample": "asp1-dz1-2024-001"}]})
    with pytest.raises(ValueError, match="private"):
        _safe_rows({"unsafe": [{"issue": "hidden:PRI-001"}]})


def test_markdown_table_escapes_cells_and_formats_missing_values():
    table = _markdown_table(
        [
            {
                "name": "first|second",
                "estimate": 0.125,
                "missing": None,
            }
        ]
    )
    assert "first\\|second" in table
    assert "0.125" in table
    assert "| - |" in table
