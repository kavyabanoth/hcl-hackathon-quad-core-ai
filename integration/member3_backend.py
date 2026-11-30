"""Metrics-module bridge used by the Streamlit Member 4 integration."""
from __future__ import annotations

import re

_METRIC_MAP = {
    "revenue": ("revenue", "Revenue", "INR Crore"),
    "operating_margin": ("operating_margin", "Operating margin", "%"),
    "headcount": ("employees", "Employee headcount", "Employees"),
}


def _fy_number(value):
    match = re.search(r"(20\d{2})", str(value or ""))
    return int(match.group(1)) if match else -1


def _to_frontend_contract(metric_key, records, pipeline_result):
    if metric_key == "attrition":
        raise NotImplementedError(
            "The current metrics module does not implement attrition comparison. "
            "Revenue, operating margin and employee headcount are supported."
        )
    if metric_key not in _METRIC_MAP:
        raise ValueError(f"Unsupported metric key: {metric_key}")

    metric_name, display_name, expected_unit = _METRIC_MAP[metric_key]
    comparison = pipeline_result.get("comparison_results", {})
    statement_groups = comparison.get("statement_groups", {})
    if not statement_groups:
        return {
            "metric": display_name, "unit": expected_unit, "data": [],
            "warnings": ["No supported financial metrics were extracted from the uploaded reports."]
        }

    # Never combine consolidated, standalone and unspecified figures.
    candidates = []
    for basis, group in statement_groups.items():
        by_year = group.get("comparisons_by_year", {})
        available_years = [
            fy for fy, metrics in by_year.items() if metrics.get(metric_name)
        ]
        if not available_years:
            continue
        selected_fy = max(available_years, key=_fy_number)
        entries = by_year[selected_fy].get(metric_name, [])
        candidates.append((len(entries), basis, selected_fy, entries))

    if not candidates:
        warnings = list(comparison.get("warnings", []))
        warnings.append(f"No {display_name.lower()} values were found in the uploaded reports.")
        return {"metric": display_name, "unit": expected_unit, "data": [], "warnings": warnings}

    basis_priority = {"consolidated": 2, "standalone": 1, "unspecified": 0}
    candidates.sort(
        key=lambda item: (item[0], basis_priority.get(item[1], -1), _fy_number(item[2])),
        reverse=True,
    )
    _, basis, financial_year, entries = candidates[0]

    report_by_company = {}
    for rec in records:
        report_by_company.setdefault(
            str(rec.get("company", "")).casefold(),
            rec.get("report") or rec.get("file_name"),
        )

    data = []
    for entry in entries:
        citations = entry.get("citations", [])
        citation = citations[-1] if citations else {}
        company = entry.get("company")
        data.append({
            "company": company,
            "value": entry.get("value"),
            "unit": entry.get("unit") or expected_unit,
            "financial_year": financial_year,
            "basis": basis,
            "report": report_by_company.get(str(company or "").casefold()),
            "page": citation.get("page"),
            "section": citation.get("section"),
            "definition": None,
            "note": f"Value method: {entry.get('method', 'reported')}.",
        })

    warnings = list(comparison.get("warnings", []))
    if len(candidates) > 1:
        alternatives = ", ".join(
            f"{item[1]} ({item[0]} companies)" for item in candidates
        )
        warnings.append(
            f"Multiple reporting bases were found ({alternatives}). "
            f"This dashboard view uses {basis} to avoid mixing bases."
        )
    return {
        "metric": display_name,
        "unit": expected_unit,
        "financial_year": financial_year,
        "basis": basis,
        "data": data,
        "warnings": warnings,
    }


def compare_records(metric_key: str, records: list[dict], scenario=None) -> dict:
    """Run Module 3's extraction, normalization, comparison and chart pipeline."""
    from metrics.pipeline import run_module3_pipeline

    evidence = []
    for rec in records:
        text = rec.get("text") or ""
        if not text.strip():
            continue
        evidence.append({
            "company": rec.get("company"),
            "financial_year": rec.get("financial_year"),
            "fy": rec.get("financial_year"),
            "source_file": rec.get("report") or rec.get("file_name") or "Annual Report",
            "pdf_page": rec.get("page"),
            "page": rec.get("page"),
            "section": rec.get("section") or "",
            "statement_type": rec.get("basis") or rec.get("statement_basis"),
            "text": text,
        })
    if not evidence:
        raise ValueError("No extracted page text is available for metric analysis.")

    result = run_module3_pipeline(evidence, output_dir="outputs/charts")
    return _to_frontend_contract(metric_key, records, result)
