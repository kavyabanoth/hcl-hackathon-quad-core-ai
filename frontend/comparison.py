"""Validation and comparability checks for Member 3's metric data.

Nothing is converted or recalculated here. Problems are reported, and values
that cannot be trusted or compared are not drawn as ordinary bars.
"""
from __future__ import annotations

import math
import numbers
import re
from dataclasses import dataclass, field
from typing import Any

from .catalog import CatalogEntry, known_companies
from .common import (MIN_REPORTS, ContractError, clean_str, name_key, normalise_year,
                     parse_page, short, squash)

# The backend's metric name must be one of these (a trailing "(...)" is ignored),
# so that e.g. "Revenue growth" is never charted as revenue.
METRICS = {
    "revenue": {"label": "Revenue", "negative": False,
                "names": {"revenue", "total revenue", "revenue from operations"}},
    "operating_margin": {"label": "Operating margin", "negative": True,
                         "names": {"operating margin", "operating profit margin", "ebit margin"}},
    "headcount": {"label": "Employee headcount", "negative": False,
                  "names": {"headcount", "employee headcount", "employee count",
                            "number of employees", "total employees"}},
    "attrition": {"label": "Employee attrition", "negative": False,
                  "names": {"attrition", "employee attrition", "attrition rate",
                            "voluntary attrition", "employee turnover"}},
}

OK = "Available"
MISSING = "Unavailable"
INVALID = "Invalid value"
CONFLICT = "Conflicting values"
UNVERIFIED = "Unknown company"


@dataclass
class Point:
    company: str
    value: float | None = None
    status: str = MISSING
    unit: str | None = None
    financial_year: str | None = None
    report: str | None = None
    page: int | None = None
    section: str | None = None
    basis: str | None = None
    definition: str | None = None
    reporting_period: str | None = None
    notes: list[str] = field(default_factory=list)

    @property
    def plottable(self) -> bool:
        return self.status == OK and self.unit is not None

    @property
    def cited(self) -> bool:
        return self.page is not None


@dataclass
class Comparison:
    metric_key: str
    metric: str
    points: list[Point]
    warnings: list[str] = field(default_factory=list)

    def unit_groups(self) -> dict[str, list[Point]]:
        groups: dict[str, list[Point]] = {}
        labels: dict[str, str] = {}
        for point in self.points:
            if point.plottable:
                label = labels.setdefault(squash(point.unit), point.unit)
                groups.setdefault(label, []).append(point)
        return groups

    def r1_gaps(self) -> list[str]:
        """What still prevents a fully traceable three-company chart."""
        gaps = []
        drawn = [p for p in self.points if p.plottable]
        if len(drawn) < MIN_REPORTS:
            gaps.append(f"Only {len(drawn)} of the required {MIN_REPORTS} companies have a usable value.")
        if any(not p.cited for p in drawn):
            gaps.append("At least one plotted value has no valid source page.")
        if any(p.financial_year is None for p in drawn):
            gaps.append("At least one plotted value has no financial year.")
        if any(p.report is None for p in drawn):
            gaps.append("At least one plotted value cannot be tied to a report.")
        return gaps


def _number(raw: Any) -> float | None:
    if isinstance(raw, bool) or not isinstance(raw, numbers.Real):
        return None
    try:
        value = float(raw)
    except OverflowError:
        return None
    return value if math.isfinite(value) else None


def _build_point(item: dict, metric_key: str, top: dict,
                 catalog: list[CatalogEntry]) -> Point:
    company = clean_str(item.get("company"))
    def inherited(name: str) -> str | None:
        # An item-level value that is present but invalid is "not stated"; it
        # must not be silently replaced by the response-level value.
        own = item.get(name)
        return clean_str(top.get(name) if own is None else own)

    point = Point(
        company=company,
        unit=inherited("unit"),
        financial_year=normalise_year(inherited("financial_year")),
        basis=inherited("basis"),
        definition=clean_str(item.get("definition")),
        reporting_period=clean_str(item.get("reporting_period")),
        section=clean_str(item.get("section")),
    )
    raw = item.get("value")
    value = _number(raw)
    if raw is None:
        point.status = MISSING
        point.notes.append("No value reported.")
    elif value is None:
        point.status = INVALID
        point.notes.append(f"Value {short(raw)} is not a finite number.")
    elif value < 0 and not METRICS[metric_key]["negative"]:
        point.status = INVALID
        point.notes.append(f"Negative value {value:g} is not valid for this metric.")
    else:
        point.value, point.status = value, OK
        if metric_key == "headcount" and not value.is_integer():
            point.notes.append("Headcount is not a whole number; check the unit.")
        if value < 0:
            point.notes.append("Negative value.")

    # Match the value to a processed report.
    report = clean_str(item.get("report"))
    matches = [e for e in catalog if e.company and name_key(e.company) == name_key(company)]
    if not matches:
        point.status, point.value = UNVERIFIED, None
        point.notes.append("Company does not match any processed report; value not shown.")
        return point

    entry = None
    if report:
        entry = next((e for e in matches if e.has_report(report)), None)
        if entry is None:
            point.notes.append(f"Report '{report}' does not belong to this company; citation rejected.")
            return point
        point.report = report
    elif len(matches) == 1:
        entry = matches[0]
        names = sorted(entry.report_names)
        point.report = names[0]
    elif len(matches) > 1:
        point.notes.append("Several reports exist for this company; the response must name one.")

    raw_page = item.get("page")
    if raw_page is None:
        point.notes.append("Missing source page: traceability is incomplete.")
    else:
        point.page = parse_page(raw_page, entry.page_count if entry else None)
        if point.page is None:
            point.notes.append(f"Invalid source page {short(raw_page, 20)}.")
        elif entry is None:
            point.page = None
            point.notes.append("Source page cannot be checked without a matching report.")
    if entry:
        point.reporting_period = point.reporting_period or entry.reporting_period
    if item.get("restated") is True:
        point.notes.append("Restated or revised figure.")
    note = clean_str(item.get("note"))
    if note:
        point.notes.append(note)
    return point


def _mismatch(points: list[Point], attr: str, label: str, require: bool = False) -> list[str]:
    present = [(p, getattr(p, attr)) for p in points]
    stated = {}
    for _, value in present:
        if value:
            stated.setdefault(squash(value), value)
    out = []
    if len(stated) > 1:
        detail = "; ".join(f"{p.company}: {v or 'not stated'}" for p, v in present)
        out.append(f"{label} differ, so values are not like-for-like ({detail}).")
    missing = [p.company for p, v in present if not v]
    if missing and (require or stated):
        out.append(f"{label} not stated for: {', '.join(missing)}.")
    return out


def validate_comparison(raw: Any, metric_key: str,
                        catalog: list[CatalogEntry]) -> Comparison:
    if metric_key not in METRICS:
        raise ContractError(f"Unknown metric key {metric_key!r}.")
    spec = METRICS[metric_key]
    if not isinstance(raw, dict):
        raise ContractError(f"Expected a dictionary, got {type(raw).__name__}.")
    metric = clean_str(raw.get("metric"))
    name = squash(re.sub(r"\([^)]*\)\s*$", "", metric or "").replace("_", " "))
    if name not in spec["names"]:
        raise ContractError(f"Requested {spec['label']} but the response metric is {short(metric)}. "
                            f"Accepted names: {', '.join(sorted(spec['names']))}.")
    data = raw.get("data")
    if not isinstance(data, list):
        raise ContractError("'data' must be a list.")

    warnings: list[str] = []
    grouped: dict[str, list[Point]] = {}
    skipped = 0
    for item in data:
        if not isinstance(item, dict) or clean_str(item.get("company")) is None:
            skipped += 1
            continue
        point = _build_point(item, metric_key, raw, catalog)
        grouped.setdefault(name_key(point.company), []).append(point)
    if skipped:
        warnings.append(f"{skipped} entry(ies) without a company name or in the wrong format were ignored.")

    points: list[Point] = []
    for group in grouped.values():
        first = group[0]
        if len(group) > 1:
            signatures = {(p.status, p.value, p.unit, p.financial_year, p.page, p.report, p.basis)
                          for p in group}
            if len(signatures) == 1:
                warnings.append(f"Duplicate entry for {first.company} was merged.")
            else:
                values = ", ".join("missing" if p.value is None else f"{p.value:g}" for p in group)
                first = Point(first.company, status=CONFLICT, unit=first.unit,
                              financial_year=first.financial_year,
                              notes=[f"Conflicting duplicate entries (values: {values}); "
                                     "none is shown."])
                warnings.append(f"Conflicting entries for {first.company}.")
        points.append(first)

    if points:
        have = {name_key(p.company) for p in points}
        for company in known_companies(catalog):
            if name_key(company) not in have:
                points.append(Point(company, notes=["No data returned for this company."]))
    else:
        warnings.append("The comparison module returned no data.")

    drawn = [p for p in points if p.plottable]
    no_unit = [p.company for p in points if p.status == OK and p.unit is None]
    if no_unit:
        warnings.append(f"No unit given, so not charted: {', '.join(no_unit)}.")
    if drawn:
        if len({squash(p.unit) for p in drawn}) > 1:
            detail = "; ".join(f"{p.company}: {p.unit}" for p in drawn)
            warnings.append(f"Units differ ({detail}). Shown on separate axes and not converted.")
        warnings += _mismatch(drawn, "financial_year", "Financial years", require=True)
        warnings += _mismatch(drawn, "reporting_period", "Reporting periods")
        warnings += _mismatch(drawn, "basis", "Reporting bases (consolidated/standalone)")
        warnings += _mismatch(drawn, "definition", "Metric definitions")
    for point in points:
        if point.status != OK:
            warnings.append(f"{point.company}: {point.status.lower()}.")
        elif not point.cited:
            warnings.append(f"{point.company}: incomplete traceability (no valid source page).")
    return Comparison(metric_key, metric, points, warnings)


def format_value(value: float) -> str:
    if value == 0:
        return "0"
    if abs(value) < 0.01:
        return f"{value:.3g}"
    if value.is_integer():
        return f"{value:,.0f}"
    return f"{value:,.2f}".rstrip("0").rstrip(".")


def table_rows(comparison: Comparison) -> list[dict]:
    """Source table. All cells are strings so missing never looks like zero."""
    rows = []
    for p in comparison.points:
        rows.append({
            "Company": p.company,
            "Value": format_value(p.value) if p.value is not None else p.status,
            "Unit": p.unit or "Not stated",
            "Financial year": p.financial_year or "Not stated",
            "Report": p.report or "Not verified",
            "Page": str(p.page) if p.page is not None else "Missing",
            "Section": p.section or "",
            "Basis": p.basis or "Not stated",
            "Notes": " ".join(p.notes),
        })
    return rows
