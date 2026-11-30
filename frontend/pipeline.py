"""Processing state for one set of reports (no Streamlit code here).

Stage values only change in response to a validator or backend result.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .catalog import CatalogEntry
from .common import MIN_REPORTS, ContractError, clean_str, squash
from .extraction_validation import normalise_extraction
from .upload_validation import UploadCheck

NOT_STARTED = "Not started"
DONE = "Done"
FAILED = "Failed"
UNAVAILABLE = "Awaiting integration"
NOT_REPORTED = "Not reported"


@dataclass
class Stage:
    state: str = NOT_STARTED
    message: str = ""


@dataclass
class ReportState:
    key: str
    file_name: str
    page_count: int | None
    data: bytes = field(default=b"", repr=False)
    extracted: Stage = field(default_factory=Stage)
    indexed: Stage = field(default_factory=Stage)
    records: list[dict] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


@dataclass
class Workspace:
    reports: dict[str, ReportState] = field(default_factory=dict)
    qa_history: list = field(default_factory=list)
    comparisons: dict = field(default_factory=dict)

    def extracted_reports(self) -> list[ReportState]:
        return [r for r in self.reports.values() if r.extracted.state == DONE]

    def indexed_reports(self) -> list[ReportState]:
        return [r for r in self.reports.values() if r.indexed.state == DONE]

    def records(self) -> list[dict]:
        return [rec for r in self.extracted_reports() for rec in r.records]

    def catalog(self) -> list[CatalogEntry]:
        entries = []
        for report in self.extracted_reports():
            page_text: dict[int, str] = {}
            for record in report.records:
                page_text[record["page"]] = page_text.get(record["page"], "") + " " + record["text"]
            entries.append(CatalogEntry(
                company=report.metadata.get("company"),
                report_names={report.file_name, *report.metadata.get("report_names", [])},
                page_count=report.page_count,
                financial_year=report.metadata.get("financial_year"),
                reporting_period=report.metadata.get("reporting_period"),
                page_text=page_text,
            ))
        return entries

    def clear_results(self) -> None:
        self.qa_history.clear()
        self.comparisons.clear()


def sync_selection(workspace: Workspace, checks: list[UploadCheck]) -> bool:
    """Make the workspace match the selected, validated files.

    Unchanged files keep their extraction. Any change to the set invalidates
    the index, answers and comparisons. Returns True if something changed.
    """
    wanted = {check.key: check for check in checks if check.ok}
    if set(wanted) == set(workspace.reports):
        return False
    updated = {}
    for key, check in wanted.items():
        report = workspace.reports.get(key) or ReportState(
            key, check.file_name, check.page_count, data=check.data)
        report.indexed = Stage()
        updated[key] = report
    workspace.reports = updated
    workspace.clear_results()
    return True


def process(workspace: Workspace, backends) -> list[str]:
    """Extract, then index. Safe to call repeatedly: finished work is skipped."""
    if len(workspace.reports) < MIN_REPORTS:
        return [f"At least {MIN_REPORTS} validated reports are required; "
                f"{len(workspace.reports)} selected. Processing was not started."]
    messages: list[str] = []

    for report in workspace.reports.values():
        if report.extracted.state == DONE:
            continue
        result = backends.extract(report.file_name, report.data)
        if not result.ok:
            state = UNAVAILABLE if result.kind == "unavailable" else FAILED
            report.extracted = Stage(state, result.message)
            messages.append(f"{report.file_name}: extraction {state.lower()} - {result.message}")
            continue
        try:
            records, metadata, warnings = normalise_extraction(
                result.data, report.file_name, report.page_count)
        except Exception as exc:  # ContractError or unexpected data types
            reason = str(exc) if isinstance(exc, ContractError) else (
                f"Malformed extraction response ({type(exc).__name__}).")
            report.extracted = Stage(FAILED, reason)
            messages.append(f"{report.file_name}: extraction failed - {reason}")
            continue
        report.records, report.metadata, report.warnings = records, metadata, warnings
        report.extracted = Stage(DONE, f"{len(records)} record(s)")
        workspace.clear_results()

    ready = workspace.extracted_reports()
    if len(ready) < MIN_REPORTS:
        for report in workspace.reports.values():
            report.indexed = Stage()
        messages.append(f"Only {len(ready)} report(s) extracted successfully; "
                        f"{MIN_REPORTS} are needed, so indexing was not started.")
        return messages

    if all(r.indexed.state == DONE for r in ready):
        return messages

    if not backends.available("member2"):
        for report in ready:
            report.indexed = Stage(UNAVAILABLE, "Question-answering module is not connected.")
        return messages
    if not backends.has_indexer():
        for report in ready:
            report.indexed = Stage(NOT_REPORTED, "No indexing function is configured, so "
                                                 "readiness is not confirmed.")
        return messages

    result = backends.index(workspace.records())
    indexed_names: set[str] = set()
    problem = ""
    if not result.ok:
        problem = result.message
    elif (not isinstance(result.data, dict) or result.data.get("status") != "indexed"
          or not isinstance(result.data.get("indexed_reports"), list)):
        problem = ("Indexing response must be {'status': 'indexed', "
                   "'indexed_reports': [file names]}.")
    else:
        indexed_names = {squash(n) for n in result.data["indexed_reports"] if clean_str(n)}

    for report in ready:
        if squash(report.file_name) in indexed_names:
            report.indexed = Stage(DONE, "Ready for questions")
        else:
            reason = problem or "Not listed as indexed by the question-answering module."
            report.indexed = Stage(FAILED, reason)
            messages.append(f"{report.file_name}: indexing failed - {reason}")
    return messages
