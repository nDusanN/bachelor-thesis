from __future__ import annotations

import zipfile
from pathlib import Path

from src.reviewer.thesis_document import (
    TEMPLATE_PATH,
    _reference_docx,
    combined_markdown,
    validate_thesis_sources,
)


def test_thesis_sources_are_submission_ready_with_personal_data():
    report = validate_thesis_sources(submission=False)
    assert report["bibliography_entry_count"] == 15
    assert report["figure_count"] >= 8
    assert report["human_audit_status"] == "not_performed"
    assert report["missing_personal_metadata"] == []
    submission_report = validate_thesis_sources(submission=True)
    assert submission_report["submission_mode"] is True
    assert submission_report["missing_personal_metadata"] == []


def test_combined_markdown_strips_working_citation_keys():
    text = combined_markdown()
    assert "]{bacchelli2013}" not in text
    assert "human_audit_status: not_performed" in text


def test_dotx_reference_is_converted_to_docx_content_type(tmp_path: Path):
    output = tmp_path / "reference.docx"
    _reference_docx(TEMPLATE_PATH, output)
    with zipfile.ZipFile(output) as archive:
        content_types = archive.read("[Content_Types].xml")
    assert b"wordprocessingml.document.main+xml" in content_types
    assert b"wordprocessingml.template.main+xml" not in content_types
