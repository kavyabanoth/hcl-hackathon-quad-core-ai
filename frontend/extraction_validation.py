"""Validate what Member 1 (document processing) returns."""
from __future__ import annotations

from typing import Any

from .common import ContractError, clean_str, name_key, normalise_year, parse_page


def _single_value(records: list[dict], field: str, label: str, warnings: list[str],
                  key=lambda v: v.casefold()) -> str | None:
    values: dict[str, str] = {}
    for record in records:
        value = clean_str(record.get(field))
        if value:
            values.setdefault(key(value), value)
    if len(values) > 1:
        warnings.append(f"Conflicting {label} values returned: {', '.join(sorted(values.values()))}.")
        return None
    if not values:
        warnings.append(f"{label.capitalize()} was not identified.")
        return None
    return next(iter(values.values()))


def normalise_extraction(raw: Any, file_name: str,
                         page_count: int | None) -> tuple[list[dict], dict, list[str]]:
    """Return (records, metadata, warnings) or raise ContractError."""
    if isinstance(raw, dict):
        raw = [raw]
    if not isinstance(raw, list):
        raise ContractError(f"Expected a list of records, got {type(raw).__name__}.")
    if not raw:
        raise ContractError("Extraction returned no records.")

    records: list[dict] = []
    bad_shape = bad_page = no_text = 0
    for item in raw:
        if not isinstance(item, dict):
            bad_shape += 1
            continue
        page = parse_page(item.get("page"), page_count)
        if page is None:
            bad_page += 1
            continue
        text = clean_str(item.get("text"))
        if text is None:
            no_text += 1
            continue
        record = dict(item)
        record.update(page=page, text=text, file_name=file_name)
        if clean_str(record.get("report")) is None:
            record["report"] = file_name
        records.append(record)

    if not records:
        raise ContractError(
            f"No usable records: {bad_shape} malformed, {bad_page} with an invalid page number, "
            f"{no_text} without text. If the report is scanned, choose a machine-readable one.")

    warnings: list[str] = []
    if bad_shape:
        warnings.append(f"{bad_shape} malformed record(s) ignored.")
    if bad_page:
        warnings.append(f"{bad_page} record(s) with an invalid page number ignored.")
    if no_text:
        warnings.append(f"{no_text} record(s) without text ignored.")

    year = _single_value(records, "financial_year", "financial year", warnings,
                         key=lambda v: normalise_year(v) or v)
    period_present = any(clean_str(r.get("reporting_period")) for r in records)
    metadata = {
        "company": _single_value(records, "company", "company name", warnings, key=name_key),
        "financial_year": normalise_year(year),
        "reporting_period": _single_value(records, "reporting_period", "reporting period", warnings)
        if period_present else None,
        "report_names": sorted({clean_str(r["report"]) for r in records}),
    }
    return records, metadata, warnings
