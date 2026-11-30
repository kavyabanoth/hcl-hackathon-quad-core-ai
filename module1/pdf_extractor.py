"""PDF text and table extraction using PyMuPDF and pdfplumber."""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO, Optional, Union

import pymupdf as fitz  # PyMuPDF
import pdfplumber

try:
    from .metadata import detect_section_heading
except ImportError:
    from metadata import detect_section_heading

PDFSource = Union[str, Path, bytes, BinaryIO]


class PDFValidationError(Exception):
    """Raised when a PDF is missing, corrupted, encrypted, empty, or unreadable."""


@dataclass
class ExtractedPage:
    """Single extracted PDF page with text, tables, and preserved page/section info."""

    page_number: int
    text: str
    tables: list[list[list[str]]] = field(default_factory=list)
    table_texts: list[str] = field(default_factory=list)
    section: str = "General"
    char_count: int = 0


@dataclass
class ExtractionResult:
    """Raw extraction output for one PDF file."""

    file_name: str
    file_path: str
    total_pages: int
    pages: list[ExtractedPage]
    total_tables: int
    is_valid: bool = True
    error_message: Optional[str] = None


def _clean_text(text: str) -> str:
    """Normalize whitespace while preserving line breaks for paragraphs and rows."""
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.splitlines()]
    cleaned_lines: list[str] = []
    blank_streak = 0
    for ln in lines:
        if not ln:
            blank_streak += 1
            if blank_streak <= 1:
                cleaned_lines.append("")
        else:
            blank_streak = 0
            cleaned_lines.append(ln)
    return "\n".join(cleaned_lines).strip()


def format_table_as_text(table: list[list[Optional[str]]]) -> str:
    """Convert a pdfplumber table matrix into clean pipe-delimited text."""
    rows: list[str] = []
    for row in table:
        if not row:
            continue
        cells = [re.sub(r"\s+", " ", str(cell or "")).strip() for cell in row]
        if any(cells):
            rows.append(" | ".join(cells))
    return "\n".join(rows)


def _extract_page_text_pymupdf(page: fitz.Page) -> str:
    """Extract reading-order text from a PyMuPDF page, handling multi-column layouts."""
    try:
        text = page.get_text("text", sort=True)
    except TypeError:
        text = page.get_text("text")
    return _clean_text(text)


def _read_source_bytes(source: PDFSource, file_name: Optional[str] = None) -> tuple[bytes, str, str]:
    """Read raw bytes and determine file name and display path from a PDF source."""
    if isinstance(source, (str, Path)):
        path = Path(source)
        if not path.exists():
            raise PDFValidationError(f"PDF file not found: {path}")
        if not path.is_file():
            raise PDFValidationError(f"Path is not a file: {path}")
        raw_bytes = path.read_bytes()
        return raw_bytes, file_name or path.name, str(path)

    if isinstance(source, bytes):
        return source, file_name or "uploaded_report.pdf", file_name or "in-memory"

    # File-like object (e.g. Streamlit UploadedFile or io.BytesIO)
    name = file_name or getattr(source, "name", "uploaded_report.pdf")
    if hasattr(source, "seek"):
        source.seek(0)
    raw_bytes = source.read()
    if hasattr(source, "seek"):
        source.seek(0)
    if not isinstance(raw_bytes, bytes):
        raise PDFValidationError(f"Unsupported stream content for '{name}'.")
    return raw_bytes, name, name


def validate_pdf_bytes(raw_bytes: bytes, file_name: str) -> None:
    """Check header and minimum size before opening PDF."""
    if not raw_bytes or len(raw_bytes) < 100:
        raise PDFValidationError(f"'{file_name}' is empty or too small to be a valid PDF.")
    header_window = raw_bytes[:1024]
    if b"%PDF-" not in header_window:
        raise PDFValidationError(f"'{file_name}' does not have a valid %PDF- header (corrupted or wrong format).")


def extract_pdf(
    source: PDFSource,
    file_name: Optional[str] = None,
    extract_tables: bool = True,
    max_pages: Optional[int] = None,
    min_alnum_chars: int = 40,
) -> ExtractionResult:
    """Extract text via PyMuPDF and tables via pdfplumber, preserving 1-based page numbers.

    Detects corrupted, encrypted, empty, or scanned/unreadable PDFs and raises PDFValidationError.
    """
    raw_bytes, resolved_name, resolved_path = _read_source_bytes(source, file_name=file_name)
    validate_pdf_bytes(raw_bytes, resolved_name)

    try:
        fitz_doc = fitz.open(stream=raw_bytes, filetype="pdf")
    except Exception as exc:
        raise PDFValidationError(f"Failed to open '{resolved_name}' with PyMuPDF (corrupted PDF): {exc}") from exc

    if fitz_doc.needs_pass:
        fitz_doc.close()
        raise PDFValidationError(f"'{resolved_name}' is password-protected/encrypted and cannot be read.")

    total_pages = len(fitz_doc)
    if total_pages == 0:
        fitz_doc.close()
        raise PDFValidationError(f"'{resolved_name}' contains 0 pages.")

    page_limit = min(total_pages, max_pages) if max_pages else total_pages
    extracted_pages: list[ExtractedPage] = []
    total_alnum = 0
    total_tables = 0
    prev_section = "Front Matter"

    plumber_doc = None
    try:
        if extract_tables:
            try:
                plumber_doc = pdfplumber.open(io.BytesIO(raw_bytes))
            except Exception as exc:
                fitz_doc.close()
                raise PDFValidationError(
                    f"Failed to open '{resolved_name}' with pdfplumber (corrupted structure): {exc}"
                ) from exc

        for idx in range(page_limit):
            page_num = idx + 1
            fitz_page = fitz_doc[idx]
            page_text = _extract_page_text_pymupdf(fitz_page)

            page_tables: list[list[list[str]]] = []
            page_table_texts: list[str] = []
            if plumber_doc is not None and idx < len(plumber_doc.pages):
                try:
                    raw_tables = plumber_doc.pages[idx].extract_tables() or []
                    for tbl in raw_tables:
                        normalized_tbl = [
                            [str(cell or "").strip() for cell in row]
                            for row in tbl
                            if row and any(str(cell or "").strip() for cell in row)
                        ]
                        if len(normalized_tbl) >= 2:
                            page_tables.append(normalized_tbl)
                            tbl_text = format_table_as_text(normalized_tbl)
                            if tbl_text:
                                page_table_texts.append(tbl_text)
                except Exception:
                    # Keep text extraction resilient even if one page has malformed drawing primitives.
                    pass

            combined_for_count = page_text + "\n" + "\n".join(page_table_texts)
            alnum_count = len(re.findall(r"[A-Za-z0-9]", combined_for_count))
            total_alnum += alnum_count
            total_tables += len(page_tables)

            section = detect_section_heading(page_text, prev_section=prev_section, page_number=page_num)
            prev_section = section

            extracted_pages.append(
                ExtractedPage(
                    page_number=page_num,
                    text=page_text,
                    tables=page_tables,
                    table_texts=page_table_texts,
                    section=section,
                    char_count=len(page_text),
                )
            )
    finally:
        fitz_doc.close()
        if plumber_doc is not None:
            plumber_doc.close()

    if total_alnum < min_alnum_chars:
        raise PDFValidationError(
            f"'{resolved_name}' appears empty or image-only/scanned "
            f"(only {total_alnum} readable alphanumeric characters across {page_limit} pages)."
        )

    return ExtractionResult(
        file_name=resolved_name,
        file_path=resolved_path,
        total_pages=total_pages,
        pages=extracted_pages,
        total_tables=total_tables,
        is_valid=True,
        error_message=None,
    )
