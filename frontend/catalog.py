"""The catalogue of reports that citations are checked against."""
from __future__ import annotations

from dataclasses import dataclass, field

from .common import name_key, squash


@dataclass
class CatalogEntry:
    company: str | None
    report_names: set[str]
    page_count: int | None
    financial_year: str | None = None
    reporting_period: str | None = None
    page_text: dict[int, str] = field(default_factory=dict)

    def has_report(self, report: str) -> bool:
        wanted = squash(report)
        return any(squash(name) == wanted for name in self.report_names)


def known_companies(catalog: list[CatalogEntry]) -> list[str]:
    names: dict[str, str] = {}
    for entry in catalog:
        if entry.company:
            names.setdefault(name_key(entry.company), entry.company)
    return list(names.values())


def find_source(catalog: list[CatalogEntry], company: str,
                report: str) -> tuple[CatalogEntry | None, str | None]:
    """Match a (company, report) pair. Returns (entry, None) or (None, problem)."""
    key = name_key(company)
    for entry in catalog:
        if entry.company and name_key(entry.company) == key and entry.has_report(report):
            return entry, None
    if any(e.company is None and e.has_report(report) for e in catalog):
        return None, (f"The company for report '{report}' was not identified by extraction, "
                      "so this citation cannot be verified.")
    if not any(e.company and name_key(e.company) == key for e in catalog):
        return None, f"'{company}' is not one of the processed companies."
    return None, f"Report '{report}' does not belong to {company}."
