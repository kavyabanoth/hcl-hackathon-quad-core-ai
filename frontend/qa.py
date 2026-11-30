"""Question handling and validation of Member 2's responses."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .catalog import CatalogEntry, find_source
from .common import (MIN_REPORTS, NOT_FOUND_MESSAGE, clean_str, parse_page, short, squash)
from .pipeline import DONE, NOT_REPORTED, Workspace

ANSWERED = "Answered"
NOT_FOUND = "Not found"
PROCESSING_ERROR = "Processing error"
UNAVAILABLE = "Integration unavailable"
MAX_QUESTION_CHARS = 1000


@dataclass
class QAOutcome:
    status: str
    answer: str = ""
    citations: list[dict] = field(default_factory=list)
    evidence: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    detail: str = ""
    question: str = ""


def validate_question(question: Any) -> str | None:
    """Return an error message, or None when the question can be sent."""
    if clean_str(question) is None:
        return "Enter a question first."
    if len(question.strip()) > MAX_QUESTION_CHARS:
        return f"Question is longer than {MAX_QUESTION_CHARS} characters."
    return None


def readiness(workspace: Workspace, backends) -> tuple[bool, str]:
    """Can questions be asked? Returns (ready, explanation_or_caveat)."""
    if not backends.available("member2"):
        return False, backends.describe("member2")
    indexed = len(workspace.indexed_reports())
    if indexed >= MIN_REPORTS:
        return True, ""
    unconfirmed = [r for r in workspace.reports.values()
                   if r.extracted.state == DONE and r.indexed.state == NOT_REPORTED]
    if len(unconfirmed) >= MIN_REPORTS:
        return True, ("Index readiness is not confirmed: no indexing function is configured "
                      "for the question-answering module.")
    return False, (f"{MIN_REPORTS} indexed reports are required ({indexed} ready). "
                   "Upload and process the reports first.")


def _check_citation(raw: Any, catalog: list[CatalogEntry]) -> tuple[dict | None, list[str]]:
    if not isinstance(raw, dict):
        return None, ["A citation was not a dictionary."]
    company, report = clean_str(raw.get("company")), clean_str(raw.get("report"))
    section = clean_str(raw.get("section"))
    if not company or not report:
        return None, ["A citation is missing the company or report name."]
    entry, note = find_source(catalog, company, report)
    if entry is None:
        return None, [note]
    notes: list[str] = []
    page = None
    if raw.get("page") is not None:
        page = parse_page(raw.get("page"), entry.page_count)
        if page is None:
            limit = f" (report has {entry.page_count} pages)" if entry.page_count else ""
            return None, [f"Invalid page number {short(raw.get('page'))} for {report}{limit}."]
    elif section is None:
        return None, [f"A citation for {report} has neither a page nor a section."]
    else:
        notes.append(f"Citation for {report} gives a section but no page number.")
    return {"company": company, "report": report, "page": page, "section": section}, notes


def _check_evidence(raw: Any, citations: list[dict],
                    catalog: list[CatalogEntry]) -> tuple[list[dict], list[str]]:
    if raw is None:
        return [], []
    if not isinstance(raw, list):
        return [], ["Evidence was not a list and has been ignored."]
    items, warnings = [], []
    for entry in raw:
        source = None
        if isinstance(entry, str):
            text = clean_str(entry)
        elif isinstance(entry, dict):
            text = clean_str(entry.get("text"))
            if any(entry.get(k) is not None for k in ("company", "report", "page")):
                source, notes = _check_citation(entry, catalog)
                if source is None:
                    warnings.append("An evidence passage with an invalid source was dropped: "
                                    + " ".join(notes))
                    continue
        else:
            text = None
        if text is None:
            warnings.append("An empty or malformed evidence item was ignored.")
            continue

        # Informational check: does the passage occur on a cited page?
        found = None
        pages = []
        for cite in ([source] if source else citations):
            match, _ = find_source(catalog, cite["company"], cite["report"])
            if match and cite["page"] in match.page_text:
                pages.append(match.page_text[cite["page"]])
        if pages:
            found = any(squash(text) in squash(p) for p in pages)
            if not found:
                warnings.append("An evidence passage could not be matched to the extracted text "
                                "of the cited page. Check it against the report.")
        items.append({"text": text, "source": source, "matched": found})
    return items, warnings


def validate_response(raw: Any, catalog: list[CatalogEntry]) -> QAOutcome:
    """Turn a raw backend response into something safe to display."""
    if not isinstance(raw, dict):
        return QAOutcome(PROCESSING_ERROR,
                         detail=f"Backend returned {type(raw).__name__} instead of a dictionary.")
    status = (clean_str(raw.get("status")) or "").lower()
    answer = clean_str(raw.get("answer"))

    if status == "error":
        return QAOutcome(PROCESSING_ERROR, detail=clean_str(raw.get("error"))
                         or answer or "The backend reported an error.")
    if status not in {"answered", "not_found", "insufficient_evidence"}:
        return QAOutcome(PROCESSING_ERROR,
                         detail=f"Unknown or missing response status: {short(raw.get('status'))}.")

    # Covers "Not found in the report." as well as "... reports."
    says_not_found = answer is not None and squash(answer).startswith("not found in the report")
    if status != "answered" or says_not_found:
        error = raw.get("error")
        if error is not None and not (isinstance(error, str) and not error.strip()):
            return QAOutcome(PROCESSING_ERROR,
                             detail=clean_str(error) or "The backend reported an error.")
        if status == "not_found" and answer is not None and not says_not_found:
            return QAOutcome(PROCESSING_ERROR, detail=(
                "Inconsistent response: status is not_found but the text is something else. "
                "The text was hidden."))
        warnings = []
        if status == "insufficient_evidence":
            warnings.append("The backend found related text but not enough evidence to answer.")
        if answer and squash(answer).rstrip(".") != squash(NOT_FOUND_MESSAGE).rstrip("."):
            warnings.append("Additional backend text was hidden because it is not a supported answer.")
        sent = raw.get("citations")
        if isinstance(sent, list) and sent:
            warnings.append("Citations sent with a not-found response were ignored.")
        return QAOutcome(NOT_FOUND, NOT_FOUND_MESSAGE, warnings=warnings)

    if answer is None:
        return QAOutcome(PROCESSING_ERROR, detail="Backend marked the question answered "
                                                  "but returned an empty answer.")
    raw_citations = raw.get("citations")
    if not isinstance(raw_citations, list):
        raw_citations = []
    citations, warnings, rejected = [], [], []
    for item in raw_citations:
        citation, notes = _check_citation(item, catalog)
        if citation is None:
            rejected.extend(notes)
        else:
            warnings.extend(notes)
            if citation not in citations:
                citations.append(citation)
    if not citations:
        reason = " ".join(rejected) if rejected else "No citations were returned."
        return QAOutcome(PROCESSING_ERROR, detail="Answer withheld because it has no valid "
                                                  f"citation. {reason}")
    if rejected:
        warnings.append("Some citations were rejected, so parts of this answer may be "
                        "unsupported: " + " ".join(rejected))
    evidence, evidence_warnings = _check_evidence(raw.get("evidence"), citations, catalog)
    warnings.extend(evidence_warnings)
    if not evidence:
        warnings.append("No supporting evidence text was supplied.")
    backend_warnings = raw.get("warnings")
    if isinstance(backend_warnings, list):
        warnings.extend(w for w in backend_warnings if clean_str(w))
    return QAOutcome(ANSWERED, answer, citations, evidence, warnings)


def ask(question: str, workspace: Workspace, backends) -> QAOutcome:
    """Ask a validated question. The caller must check validate_question first."""
    ready, reason = readiness(workspace, backends)
    if not ready:
        status = UNAVAILABLE if not backends.available("member2") else PROCESSING_ERROR
        outcome = QAOutcome(status, detail=reason)
    else:
        result = backends.answer(question.strip())
        if result.ok:
            try:
                outcome = validate_response(result.data, workspace.catalog())
            except Exception as exc:  # unexpected types must not crash the app
                outcome = QAOutcome(PROCESSING_ERROR, detail="Malformed backend response "
                                                            f"({type(exc).__name__}).")
        else:
            status = UNAVAILABLE if result.kind == "unavailable" else PROCESSING_ERROR
            outcome = QAOutcome(status, detail=result.message)
    outcome.question = question.strip()
    return outcome
