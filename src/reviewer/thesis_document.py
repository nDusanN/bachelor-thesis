"""Validate and build the Serbian-Latin thesis with the official ETF styles."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

from .artifacts import atomic_write_json, atomic_write_text
from .preflight import REPOSITORY_ROOT, sha256_file


THESIS_DOCUMENT_VERSION = "thesis-document-build-v1.0.0"
TEMPLATE_PATH = REPOSITORY_ROOT / "docs/template/thesis-template.dotx"
TEMPLATE_SHA256 = "3ffaf56f6d7b1c60ef70ac2ac79843ebc8fa14302a267624fc6c73b48324d7f4"
CHAPTER_PATHS = tuple(
    REPOSITORY_ROOT / "thesis" / name
    for name in (
        "00-naslovna-i-sazetak.md",
        "01-uvod.md",
        "02-problem-i-teorijske-osnove.md",
        "03-srodni-radovi.md",
        "04-skup-podataka-i-referentne-anotacije.md",
        "05-metodologija-i-eksperimentalni-protokol.md",
        "06-implementacija-sistema.md",
        "07-rezultati.md",
        "08-diskusija-i-pretnje-validnosti.md",
        "09-uputstvo-za-koriscenje-i-studija-slucaja.md",
        "10-zakljucak-i-buduci-rad.md",
        "11-literatura.md",
    )
)
APPENDIX_PATHS = tuple(
    REPOSITORY_ROOT / "thesis/prilozi" / name
    for name in (
        "A-reproducibilnost.md",
        "B-matrica-sledljivosti.md",
    )
)
SUBMISSION_PATHS = (*CHAPTER_PATHS, *APPENDIX_PATHS)
PLACEHOLDER = re.compile(r"\[(?:TODO|REZULTAT|SLIKA|HW|PROVERITI)(?::|\])")
CITATION = re.compile(r"\[(?P<number>[0-9]+)\]\{(?P<key>[a-z0-9_]+)\}")
BIBLIOGRAPHY_ENTRY = re.compile(r"^\[(?P<number>[0-9]+)\]\s", re.MULTILINE)
TABLE_CAPTION = re.compile(r"\*\*Tabela (?P<chapter>[0-9]+)\.(?P<number>[0-9]+)\.")
FIGURE_CAPTION = re.compile(r"!\[Slika (?P<chapter>[0-9]+)\.(?P<number>[0-9]+)\.")
WORKING_KEY = re.compile(r"(\[[0-9]+\])\{[a-z0-9_]+\}")
WORD_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W = f"{{{WORD_NS}}}"


def _source_texts() -> dict[Path, str]:
    return {
        path: path.read_text(encoding="utf-8")
        for path in SUBMISSION_PATHS
    }


def _validate_number_sequence(
    label: str,
    matches: list[tuple[int, int]],
) -> None:
    by_chapter: dict[int, list[int]] = {}
    for chapter, number in matches:
        by_chapter.setdefault(chapter, []).append(number)
    for chapter, numbers in by_chapter.items():
        unique = sorted(set(numbers))
        if len(unique) != len(numbers):
            raise ValueError(f"duplicate {label} number in chapter {chapter}")
        if unique != list(range(1, max(unique) + 1)):
            raise ValueError(
                f"{label} numbering has a gap in chapter {chapter}: {unique}"
            )


def validate_thesis_sources(*, submission: bool = False) -> dict[str, Any]:
    """Validate placeholders, citations, captions, figures, and private boundaries."""

    texts = _source_texts()
    placeholders = {
        path.relative_to(REPOSITORY_ROOT).as_posix(): len(PLACEHOLDER.findall(text))
        for path, text in texts.items()
        if PLACEHOLDER.search(text)
    }
    if placeholders:
        raise ValueError(f"submission sources retain placeholders: {placeholders}")

    missing_personal = {
        "study_program": "Studijski program | **Nije dostavljeno" in texts[CHAPTER_PATHS[0]],
        "candidate": "Kandidat | **Nije dostavljeno" in texts[CHAPTER_PATHS[0]],
        "mentor": "Mentor | **Nije dostavljeno" in texts[CHAPTER_PATHS[0]],
    }
    if submission and any(missing_personal.values()):
        names = ", ".join(key for key, missing in missing_personal.items() if missing)
        raise ValueError(f"submission metadata is incomplete: {names}")

    citation_by_number: dict[int, str] = {}
    first_appearance: list[int] = []
    citation_count = 0
    for path in CHAPTER_PATHS[:-1]:
        for match in CITATION.finditer(texts[path]):
            number = int(match.group("number"))
            key = match.group("key")
            citation_count += 1
            previous = citation_by_number.setdefault(number, key)
            if previous != key:
                raise ValueError(
                    f"citation {number} uses both {previous!r} and {key!r}"
                )
            if number not in first_appearance:
                first_appearance.append(number)
    expected_numbers = list(range(1, len(citation_by_number) + 1))
    if first_appearance != expected_numbers:
        raise ValueError(
            "citations are not numbered by first appearance: "
            f"{first_appearance}"
        )
    bibliography_numbers = [
        int(match.group("number"))
        for match in BIBLIOGRAPHY_ENTRY.finditer(texts[CHAPTER_PATHS[-1]])
    ]
    if bibliography_numbers != expected_numbers:
        raise ValueError(
            "bibliography numbering differs from cited references: "
            f"{bibliography_numbers}"
        )

    tables = [
        (int(match.group("chapter")), int(match.group("number")))
        for text in texts.values()
        for match in TABLE_CAPTION.finditer(text)
    ]
    figures = [
        (int(match.group("chapter")), int(match.group("number")))
        for text in texts.values()
        for match in FIGURE_CAPTION.finditer(text)
    ]
    _validate_number_sequence("table", tables)
    _validate_number_sequence("figure", figures)

    figure_paths = []
    image_pattern = re.compile(r"!\[[^\]]+\]\((?P<path>[^)]+)\)")
    for source, text in texts.items():
        for match in image_pattern.finditer(text):
            path = (source.parent / match.group("path")).resolve()
            if not path.is_file():
                raise FileNotFoundError(f"thesis figure is missing: {path}")
            if not path.is_relative_to((REPOSITORY_ROOT / "thesis").resolve()):
                raise ValueError("thesis figure must stay in the public thesis tree")
            figure_paths.append(path)

    joined = "\n".join(texts.values())
    if "human_audit_status: not_performed" not in joined:
        raise ValueError("thesis must retain human_audit_status: not_performed")
    private_patterns = (
        re.compile(r"asp1-dz1-[0-9]"),
        re.compile(r"TASK-[a-f0-9]{8}"),
    )
    if any(pattern.search(joined) for pattern in private_patterns):
        raise ValueError("thesis source contains a private sample/task identifier")

    return {
        "schema_version": "thesis-source-check-v1.0.0",
        "submission_mode": submission,
        "source_file_count": len(texts),
        "citation_count": citation_count,
        "bibliography_entry_count": len(bibliography_numbers),
        "table_count": len(tables),
        "figure_count": len(figures),
        "figure_file_count": len(figure_paths),
        "missing_personal_metadata": [
            key for key, missing in missing_personal.items() if missing
        ],
        "human_audit_status": "not_performed",
        "human_audit_status_scope": "frozen_reference_used_for_scoring",
    }


def _page_break() -> str:
    return (
        "\n\n```{=openxml}\n"
        '<w:p><w:r><w:br w:type="page"/></w:r></w:p>\n'
        "```\n\n"
    )


def _static_contents() -> str:
    lines = ["# Sadržaj", ""]
    for path in (*CHAPTER_PATHS[1:], *APPENDIX_PATHS):
        for raw in path.read_text(encoding="utf-8").splitlines():
            match = re.match(r"^(#{1,3})\s+(.+)$", raw)
            if match is None:
                continue
            level = len(match.group(1))
            title = match.group(2).strip()
            if level == 1:
                lines.append(f"- **{title}**")
            else:
                lines.append(f"{'  ' * (level - 1)}- {title}")
    return "\n".join(lines) + "\n"


def _front_matter(text: str) -> str:
    def value(label: str) -> str:
        match = re.search(
            rf"^\|\s*{re.escape(label)}\s*\|\s*(.*?)\s*\|$",
            text,
            re.MULTILINE,
        )
        if match is None:
            raise ValueError(f"front-matter field is missing: {label}")
        return match.group(1)

    institution = value("Ustanova").replace(", ", "\n", 1)
    study = value("Studijski program")
    thesis_type = value("Vrsta rada")
    title = value("Naslov (srpski)")
    candidate = value("Kandidat")
    mentor = value("Mentor")
    committee = value("Članovi komisije")
    place = value("Mesto i datum")
    _, summary = text.split("## Sažetak (srpski)", maxsplit=1)
    summary = "# Sažetak" + summary
    summary = summary.replace(
        "\n---\n\n## Abstract (English)",
        _page_break() + "# Abstract",
    )
    cover = f"""
::: {{custom-style="Zaglavlje naslovne strane"}}
{institution}
:::

::: {{custom-style="Podnaslov teze"}}
{study}

{thesis_type}
:::

::: {{custom-style="Naslov teze"}}
{title}
:::

::: {{custom-style="Naslovna kandidat i mentor"}}
**Mentor:** {mentor}

**Kandidat:** {candidate}

**Članovi komisije:** {committee}
:::

::: {{custom-style="Vreme predaje teze"}}
{place}
:::
"""
    return cover.strip() + _page_break() + summary


def combined_markdown() -> str:
    parts = []
    for index, path in enumerate(SUBMISSION_PATHS):
        text = path.read_text(encoding="utf-8")
        if path == CHAPTER_PATHS[0]:
            text = text.split("\n## Struktura sadržaja", maxsplit=1)[0]
            text = _front_matter(text)
        elif index:
            parts.append(_page_break())
        if index == 1:
            parts.append(_static_contents())
            parts.append(_page_break())
        parts.append(WORKING_KEY.sub(r"\1", text).rstrip() + "\n")
    return "".join(parts)


def _reference_docx(source: Path, output: Path) -> None:
    template_content_type = (
        "application/vnd.openxmlformats-officedocument."
        "wordprocessingml.template.main+xml"
    )
    document_content_type = (
        "application/vnd.openxmlformats-officedocument."
        "wordprocessingml.document.main+xml"
    )
    with zipfile.ZipFile(source) as archive, zipfile.ZipFile(
        output,
        "w",
        compression=zipfile.ZIP_DEFLATED,
    ) as target:
        for name in sorted(archive.namelist()):
            content = archive.read(name)
            if name == "[Content_Types].xml":
                content = content.replace(
                    template_content_type.encode("ascii"),
                    document_content_type.encode("ascii"),
                )
            info = zipfile.ZipInfo(name, date_time=(2026, 8, 31, 9, 47, 34))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o600 << 16
            target.writestr(info, content)


def _style_ids(styles_root: ET.Element) -> dict[str, str]:
    output = {}
    for style in styles_root.findall(f".//{W}style"):
        name = style.find(f"{W}name")
        style_id = style.get(f"{W}styleId")
        if name is not None and style_id is not None:
            value = name.get(f"{W}val")
            if value is not None:
                output[value] = style_id
    return output


def _paragraph_text(paragraph: ET.Element) -> str:
    return "".join(node.text or "" for node in paragraph.findall(f".//{W}t"))


def _apply_etf_styles(document: bytes, styles: bytes) -> bytes:
    root = ET.fromstring(document)
    style_root = ET.fromstring(styles)
    ids = _style_ids(style_root)
    required = {
        "I nivo naslova - Poglavlje",
        "II nivo naslova - Potpoglavlje",
        "III nivo naslova - Odeljak",
        "IV nivo naslova - Pododeljak",
        "Osnovni tekst",
        "Sadržaj/Literatura",
        "Prilog - I nivo naslova",
        "Prilog - II nivo naslova",
        "Prilog - III nivo naslova",
        "Prilog - IV nivo naslova",
    }
    missing = required - set(ids)
    if missing:
        raise ValueError(f"ETF template lacks required styles: {sorted(missing)}")
    heading_styles = {
        "Heading1": "I nivo naslova - Poglavlje",
        "Heading2": "II nivo naslova - Potpoglavlje",
        "Heading3": "III nivo naslova - Odeljak",
        "Heading4": "IV nivo naslova - Pododeljak",
    }
    appendix_heading_styles = {
        "Heading1": "Prilog - I nivo naslova",
        "Heading2": "Prilog - II nivo naslova",
        "Heading3": "Prilog - III nivo naslova",
        "Heading4": "Prilog - IV nivo naslova",
    }
    appendix = False
    for paragraph in root.findall(f".//{W}p"):
        text = _paragraph_text(paragraph).strip()
        properties = paragraph.find(f"{W}pPr")
        style = properties.find(f"{W}pStyle") if properties is not None else None
        current = style.get(f"{W}val") if style is not None else None
        if text.startswith("Prilog A"):
            appendix = True
        target_name: str | None = None
        if current in heading_styles:
            if text in {"Sadržaj", "Literatura"}:
                target_name = "Sadržaj/Literatura"
            elif appendix:
                target_name = appendix_heading_styles[current]
            else:
                target_name = heading_styles[current]
        elif current in {None, "Normal", "BodyText", "FirstParagraph"} and text:
            target_name = "Osnovni tekst"
        if target_name is None:
            continue
        if properties is None:
            properties = ET.Element(f"{W}pPr")
            paragraph.insert(0, properties)
        if style is None:
            style = ET.Element(f"{W}pStyle")
            properties.insert(0, style)
        style.set(f"{W}val", ids[target_name])
    ET.register_namespace("w", WORD_NS)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def _normalize_docx(path: Path) -> None:
    with zipfile.ZipFile(path) as archive:
        contents = {name: archive.read(name) for name in archive.namelist()}
    contents["word/document.xml"] = _apply_etf_styles(
        contents["word/document.xml"],
        contents["word/styles.xml"],
    )
    core = contents.get("docProps/core.xml")
    if core is not None:
        text = core.decode("utf-8")
        text = re.sub(
            r"<dcterms:(?:created|modified)[^>]*>.*?</dcterms:(?:created|modified)>",
            "",
            text,
        )
        contents["docProps/core.xml"] = text.encode("utf-8")
    temporary = path.with_suffix(".normalized.tmp")
    with zipfile.ZipFile(
        temporary,
        "w",
        compression=zipfile.ZIP_DEFLATED,
    ) as target:
        for name, content in sorted(contents.items()):
            info = zipfile.ZipInfo(name, date_time=(2026, 8, 31, 9, 47, 34))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o600 << 16
            target.writestr(info, content)
    os.replace(temporary, path)
    os.chmod(path, 0o600)


def verify_docx(path: Path) -> dict[str, Any]:
    if not zipfile.is_zipfile(path):
        raise ValueError(f"generated DOCX is not an Open XML package: {path}")
    with zipfile.ZipFile(path) as archive:
        names = set(archive.namelist())
        required = {
            "[Content_Types].xml",
            "word/document.xml",
            "word/styles.xml",
            "docProps/core.xml",
        }
        if not required <= names:
            raise ValueError(f"generated DOCX lacks: {sorted(required - names)}")
        document = ET.fromstring(archive.read("word/document.xml"))
        text = "\n".join(
            node.text or "" for node in document.findall(f".//{W}t")
        )
        if PLACEHOLDER.search(text) or re.search(r"\]\{[a-z0-9_]+\}", text):
            raise ValueError("generated DOCX retains a source placeholder or citation key")
        if "human_audit_status: not_performed" not in text:
            raise ValueError("generated DOCX omits the human-audit limitation")
        for heading in ("1. Uvod", "7. Rezultati", "10. Zaključak", "Literatura"):
            if heading not in text:
                raise ValueError(f"generated DOCX lacks expected section: {heading}")
        media = [
            name for name in names if name.startswith("word/media/") and not name.endswith("/")
        ]
        styles = ET.fromstring(archive.read("word/styles.xml"))
        style_names = set(_style_ids(styles))
        for name in (
            "I nivo naslova - Poglavlje",
            "Osnovni tekst",
            "Prilog - I nivo naslova",
        ):
            if name not in style_names:
                raise ValueError(f"generated DOCX lacks ETF style: {name}")
    return {
        "docx_sha256": sha256_file(path),
        "docx_size_bytes": path.stat().st_size,
        "embedded_media_count": len(media),
    }


def _export_pdf_with_word(docx_path: Path, pdf_path: Path) -> None:
    script = """
on run argv
    set inputPath to item 1 of argv
    set outputPath to item 2 of argv
    tell application "Microsoft Word"
        open file name inputPath
        set activeDoc to active document
        save as activeDoc file name outputPath file format format PDF
        close activeDoc saving no
    end tell
end run
"""
    subprocess.run(
        ["osascript", "-", str(docx_path.resolve()), str(pdf_path.resolve())],
        input=script,
        text=True,
        check=True,
        capture_output=True,
        timeout=180,
    )
    if not pdf_path.is_file():
        raise RuntimeError("Microsoft Word did not create the requested PDF")
    os.chmod(pdf_path, 0o600)


def _export_pdf(docx_path: Path, pdf_path: Path) -> str:
    soffice = shutil.which("soffice")
    if soffice is not None:
        pdf_path.unlink(missing_ok=True)
        with tempfile.TemporaryDirectory(prefix="thesis-libreoffice-") as profile:
            completed = subprocess.run(
                [
                    soffice,
                    "--headless",
                    f"-env:UserInstallation=file://{profile}",
                    "--convert-to",
                    "pdf:writer_pdf_Export",
                    "--outdir",
                    str(pdf_path.parent),
                    str(docx_path),
                ],
                check=True,
                capture_output=True,
                text=True,
                timeout=180,
            )
        if not pdf_path.is_file():
            message = completed.stderr.strip() or completed.stdout.strip()
            raise RuntimeError(f"LibreOffice PDF export failed: {message}")
        os.chmod(pdf_path, 0o600)
        version = subprocess.run(
            [soffice, "--version"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        return version
    _export_pdf_with_word(docx_path, pdf_path)
    return "Microsoft Word"


def verify_pdf(path: Path) -> dict[str, Any]:
    if not path.is_file() or path.stat().st_size < 10_000:
        raise ValueError("generated PDF is missing or implausibly small")
    with path.open("rb") as stream:
        if stream.read(5) != b"%PDF-":
            raise ValueError("generated PDF has an invalid header")
    return {
        "pdf_sha256": sha256_file(path),
        "pdf_size_bytes": path.stat().st_size,
    }


def build_thesis_document(
    output_dir: str | Path,
    *,
    submission: bool = False,
    export_pdf: bool = True,
) -> dict[str, Any]:
    """Build a mentor DOCX and optional PDF, then write an integrity manifest."""

    source_report = validate_thesis_sources(submission=submission)
    if sha256_file(TEMPLATE_PATH) != TEMPLATE_SHA256:
        raise ValueError("ETF template differs from the pinned repository artifact")
    pandoc = shutil.which("pandoc")
    if pandoc is None:
        raise FileNotFoundError("pandoc is required to build the thesis DOCX")
    version = subprocess.run(
        [pandoc, "--version"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.splitlines()[0]

    output = Path(output_dir).resolve()
    output.mkdir(parents=True, exist_ok=True)
    os.chmod(output, 0o700)
    markdown_path = output / "thesis-combined.md"
    audience = "submission" if submission else "mentor"
    docx_path = output / f"bachelor-thesis-{audience}.docx"
    pdf_path = output / f"bachelor-thesis-{audience}.pdf"
    manifest_path = output / "artifact-manifest.json"
    atomic_write_text(markdown_path, combined_markdown(), mode=0o600)

    with tempfile.TemporaryDirectory(prefix="thesis-reference-") as temporary:
        reference = Path(temporary) / "etf-reference.docx"
        _reference_docx(TEMPLATE_PATH, reference)
        environment = {
            **os.environ,
            "SOURCE_DATE_EPOCH": "1788169653",
        }
        subprocess.run(
            [
                pandoc,
                str(markdown_path),
                "--from=markdown+raw_attribute",
                "--to=docx",
                "--standalone",
                f"--reference-doc={reference}",
                f"--resource-path={REPOSITORY_ROOT / 'thesis'}:{REPOSITORY_ROOT}",
                f"--output={docx_path}",
                "--metadata=lang:sr-Latn",
            ],
            cwd=REPOSITORY_ROOT,
            check=True,
            capture_output=True,
            text=True,
            env=environment,
        )
    _normalize_docx(docx_path)
    document_report = verify_docx(docx_path)

    pdf_report: dict[str, Any] | None = None
    pdf_exporter: str | None = None
    if export_pdf:
        if (
            shutil.which("soffice") is None
            and not (Path("/Applications") / "Microsoft Word.app").is_dir()
        ):
            raise FileNotFoundError(
                "LibreOffice or Microsoft Word is required for PDF export"
            )
        pdf_exporter = _export_pdf(docx_path, pdf_path)
        pdf_report = verify_pdf(pdf_path)

    manifest = {
        "schema_version": THESIS_DOCUMENT_VERSION,
        "build_mode": "submission" if submission else "mentor",
        "template_sha256": TEMPLATE_SHA256,
        "pandoc_version": version,
        "pdf_exporter": pdf_exporter,
        "source_check": source_report,
        "human_audit_status": "not_performed",
        "human_audit_status_scope": "frozen_reference_used_for_scoring",
        "artifacts": {
            "combined_markdown": {
                "path": markdown_path.name,
                "sha256": sha256_file(markdown_path),
            },
            "docx": {
                "path": docx_path.name,
                **document_report,
            },
            "pdf": (
                {"path": pdf_path.name, **pdf_report}
                if pdf_report is not None
                else None
            ),
        },
    }
    atomic_write_json(manifest_path, manifest, mode=0o600)
    return manifest
