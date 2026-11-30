"""TEMPORARY MOCK BACKENDS. Every company, report and number here is invented.

Delete-safe: only demo mode imports this module. The mock question answering is a
fixed lookup table; it does not retrieve or reason, by design.
"""
from __future__ import annotations

import copy

from frontend.common import NOT_FOUND_MESSAGE, squash
from frontend.pipeline import Workspace, process, sync_selection
from frontend.upload_validation import UploadCheck
from integration.base import ERROR, OK, Result

YEAR = "2024-25"
MONEY = "₹ crore (sample)"
PAGE_COUNT = 100

# letter: revenue, margin, headcount, attrition, pages
_FIGURES = {
    "A": (1000, 20.0, 500, 12.0, {"revenue": 11, "operating_margin": 12, "headcount": 21, "attrition": 22}),
    "B": (800, 15.0, 400, 14.0, {"revenue": 13, "operating_margin": 14, "headcount": 23, "attrition": 24}),
    "C": (600, 10.0, 300, None, {"revenue": 15, "operating_margin": 16, "headcount": 25, "attrition": None}),
}


def company(letter: str) -> str:
    return f"Sample Company {letter}"


def report(letter: str) -> str:
    return f"SAMPLE_Report_{letter}.pdf"


def sentence(letter: str, metric: str) -> str:
    revenue, margin, headcount, attrition, _ = _FIGURES[letter]
    name = company(letter)
    return {
        "revenue": f"[SAMPLE] {name} reported revenue of {revenue:,} crore rupees in FY{YEAR}.",
        "operating_margin": f"[SAMPLE] {name} reported an operating margin of {margin} percent.",
        "headcount": f"[SAMPLE] {name} had {headcount} employees at year end.",
        "attrition": f"[SAMPLE] {name} reported employee attrition of {attrition} percent.",
    }[metric]


def _records(letter: str) -> list[dict]:
    pages = _FIGURES[letter][4]
    return [{"company": company(letter), "financial_year": YEAR, "report": report(letter),
             "page": page, "section": "Sample section", "text": sentence(letter, metric),
             "is_mock": True}
            for metric, page in pages.items() if page is not None]


def _answer(letter: str, metric: str, text: str) -> dict:
    cite = {"company": company(letter), "report": report(letter),
            "page": _FIGURES[letter][4][metric], "section": "Sample section"}
    return {"status": "answered", "answer": text, "citations": [cite],
            "evidence": [{"text": sentence(letter, metric), **cite}], "is_mock": True}


_NOT_FOUND = {"status": "not_found", "answer": NOT_FOUND_MESSAGE, "citations": [],
              "evidence": [], "is_mock": True}

# The five demonstration examples: three answerable, two unanswerable.
SAMPLE_QUESTIONS = {
    "What was Sample Company A's revenue in FY2024-25?":
        _answer("A", "revenue", "[SAMPLE] Revenue was ₹ 1,000 crore."),
    "How many employees did Sample Company B have?":
        _answer("B", "headcount", "[SAMPLE] The headcount was 400."),
    "What was Sample Company A's employee attrition?":
        _answer("A", "attrition", "[SAMPLE] Attrition was 12 percent."),
    "What was Sample Company C's employee attrition?": _NOT_FOUND,
    "What will Sample Company A's share price be next year?": _NOT_FOUND,
}
ERROR_QUESTION = "Simulate a backend error"

SCENARIOS = {
    "complete": "All sample values",
    "missing_value": "One value missing",
    "unit_mismatch": "Different units",
    "year_mismatch": "Different financial years",
    "missing_citation": "One citation missing",
    "empty": "Empty dataset",
}

_METRIC_INFO = {"revenue": ("Revenue", MONEY, 0), "operating_margin": ("Operating margin", "% (sample)", 1),
                "headcount": ("Employee headcount", "employees (sample)", 2),
                "attrition": ("Employee attrition", "% (sample)", 3)}


class DemoBackends:
    mode = "demo"
    is_mock = True

    def available(self, member):
        return True

    def describe(self, member):
        return "Simulated with fictional sample data."

    def has_indexer(self):
        return True

    def extract(self, file_name, data):
        for letter in _FIGURES:
            if file_name == report(letter):
                return Result(OK, data=_records(letter))
        return Result(ERROR, message="Sample mode never processes uploaded files.")

    def index(self, records):
        names = sorted({r["file_name"] for r in records})
        return Result(OK, data={"status": "indexed", "indexed_reports": names, "is_mock": True})

    def answer(self, question):
        if squash(question) == squash(ERROR_QUESTION):
            return Result(ERROR, message="Simulated backend failure (sample mode).")
        for known, response in SAMPLE_QUESTIONS.items():
            if squash(known).rstrip("?") == squash(question).rstrip("?"):
                return Result(OK, data=copy.deepcopy(response))
        return Result(OK, data=copy.deepcopy(_NOT_FOUND))

    def compare(self, metric_key, records, scenario="complete"):
        label, unit, position = _METRIC_INFO[metric_key]
        data = []
        for letter, figures in _FIGURES.items():
            data.append({"company": company(letter), "value": figures[position],
                         "page": figures[4][metric_key], "report": report(letter)})
        if scenario == "missing_value":
            data[1].update(value=None, page=None)
        elif scenario == "unit_mismatch":
            data[1]["unit"] = unit + " [different unit]"
        elif scenario == "year_mismatch":
            data[2]["financial_year"] = "2023-24"
        elif scenario == "missing_citation":
            data[0]["page"] = None
        elif scenario == "empty":
            data = []
        return Result(OK, data={"metric": label, "unit": unit, "financial_year": YEAR,
                                "data": data, "is_mock": True})


def demo_workspace() -> Workspace:
    """Run the sample reports through the same pipeline as real ones."""
    workspace = Workspace()
    checks = [UploadCheck(report(x), f"sample-{x}", 0, ok=True, page_count=PAGE_COUNT)
              for x in _FIGURES]
    sync_selection(workspace, checks)
    process(workspace, DemoBackends())
    return workspace
