"""Document processing pipeline combining PDF extraction and metadata identification."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional, Sequence

try:
    from .metadata import (
        DocumentMetadata,
        detect_statement_basis,
        identify_company_name,
        identify_financial_year,
    )
    from .pdf_extractor import ExtractionResult, PDFSource, PDFValidationError, extract_pdf
except ImportError:
    from metadata import (
        DocumentMetadata,
        detect_statement_basis,
        identify_company_name,
        identify_financial_year,
    )
    from pdf_extractor import ExtractionResult, PDFSource, PDFValidationError, extract_pdf


@dataclass
class ProcessedRecord:
    """Structured per-page output passed to RAG (Module 2) and Metric Extraction (Module 3)."""

    company: str
    year: str
    fiscal_year_end: Optional[int]
    report_name: str
    file_name: str
    page_number: int
    section: str
    statement_basis: str
    text: str
    raw_text: str
    tables: list[list[list[str]]] = field(default_factory=list)
    table_texts: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ProcessedDocument:
    """Complete processed annual report with metadata and structured page records."""

    metadata: DocumentMetadata
    records: list[ProcessedRecord]

    def to_records_dicts(self) -> list[dict]:
        return [r.to_dict() for r in self.records]


class DocumentProcessor:
    """Process annual-report PDFs into structured records with metadata and validation."""

    def __init__(self, extract_tables: bool = True, max_pages: Optional[int] = None):
        self.extract_tables = extract_tables
        self.max_pages = max_pages

    def process_single(self, source: PDFSource, file_name: Optional[str] = None) -> ProcessedDocument:
        """Extract and structure one annual-report PDF."""
        extraction: ExtractionResult = extract_pdf(
            source,
            file_name=file_name,
            extract_tables=self.extract_tables,
            max_pages=self.max_pages,
        )

        page_texts = [p.text for p in extraction.pages]
        company = identify_company_name(page_texts, extraction.file_name)
        financial_year, fy_end, raw_years = identify_financial_year(page_texts, extraction.file_name)
        report_name = Path(extraction.file_name).stem.replace("_", " ").strip() or f"{company} Annual Report"

        sections_seen: list[str] = []
        has_consolidated = False
        has_standalone = False
        records: list[ProcessedRecord] = []

        for page in extraction.pages:
            if page.section not in sections_seen:
                sections_seen.append(page.section)

            basis = detect_statement_basis(f"{page.section}\n{page.text[:800]}")
            if basis == "consolidated":
                has_consolidated = True
            elif basis == "standalone":
                has_standalone = True

            combined_parts = [page.text] if page.text else []
            for idx, tbl_txt in enumerate(page.table_texts, start=1):
                combined_parts.append(f"[Table {idx}]\n{tbl_txt}")
            combined_text = "\n\n".join(combined_parts).strip()

            records.append(
                ProcessedRecord(
                    company=company,
                    year=financial_year,
                    fiscal_year_end=fy_end,
                    report_name=report_name,
                    file_name=extraction.file_name,
                    page_number=page.page_number,
                    section=page.section,
                    statement_basis=basis,
                    text=combined_text,
                    raw_text=page.text,
                    tables=page.tables,
                    table_texts=page.table_texts,
                )
            )

        readable_pages = sum(1 for p in extraction.pages if p.char_count > 0 or p.tables)
        metadata = DocumentMetadata(
            file_name=extraction.file_name,
            file_path=extraction.file_path,
            report_name=report_name,
            company=company,
            financial_year=financial_year,
            fiscal_year_end=fy_end,
            raw_year_mentions=raw_years,
            total_pages=extraction.total_pages,
            readable_pages=readable_pages,
            total_tables=extraction.total_tables,
            is_consolidated_present=has_consolidated,
            is_standalone_present=has_standalone,
            sections_detected=sections_seen,
            status="ok",
            error_message=None,
        )
        return ProcessedDocument(metadata=metadata, records=records)

    def process_batch(
        self,
        sources: Sequence[PDFSource],
        file_names: Optional[Sequence[Optional[str]]] = None,
        require_count: Optional[int] = 3,
        strict_count: bool = False,
    ) -> tuple[list[ProcessedDocument], list[dict]]:
        """Process a batch of PDFs (default expecting 3 annual reports).

        Returns:
            (processed_docs, status_reports)
        """
        if not sources:
            raise PDFValidationError("No PDF files provided.")

        if strict_count and require_count is not None and len(sources) != require_count:
            raise PDFValidationError(
                f"Expected {require_count} annual-report PDF files, but received {len(sources)}."
            )

        names = list(file_names) if file_names is not None else [None] * len(sources)
        processed_docs: list[ProcessedDocument] = []
        status_reports: list[dict] = []

        if require_count is not None and len(sources) != require_count:
            status_reports.append(
                {
                    "file_name": "Batch Validation",
                    "status": "warning",
                    "message": (
                        f"Recommended {require_count} annual-report PDFs for full comparison; "
                        f"received {len(sources)}."
                    ),
                }
            )

        for idx, src in enumerate(sources):
            fname = names[idx] if idx < len(names) else None
            display_name = fname or (Path(src).name if isinstance(src, (str, Path)) else getattr(src, "name", f"PDF #{idx+1}"))
            try:
                doc = self.process_single(src, file_name=fname)
                processed_docs.append(doc)
                status_reports.append(
                    {
                        "file_name": doc.metadata.file_name,
                        "company": doc.metadata.company,
                        "year": doc.metadata.financial_year,
                        "pages": doc.metadata.total_pages,
                        "tables": doc.metadata.total_tables,
                        "status": "ok",
                        "message": "Extracted successfully.",
                    }
                )
            except PDFValidationError as exc:
                status_reports.append(
                    {
                        "file_name": display_name,
                        "company": None,
                        "year": None,
                        "pages": 0,
                        "tables": 0,
                        "status": "error",
                        "message": str(exc),
                    }
                )

        return processed_docs, status_reports
