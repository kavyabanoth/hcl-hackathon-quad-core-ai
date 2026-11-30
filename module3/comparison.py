"""
comparison.py

Compares companies using normalized financial records from data_normalizer.py.
No company financial data is hardcoded in this file.

Core Metrics:
- Revenue Growth (%) = ((Current Year Revenue - Previous Year Revenue) / Previous Year Revenue) * 100
- Operating Margin (%) = Reported operating margin if available; otherwise (Operating Profit / Revenue) * 100
- Headcount Change (%) = ((Current Employees - Previous Employees) / Previous Employees) * 100

Key Guarantees:
- Compares companies only across matching financial years
- Separates consolidated, standalone, and unspecified figures (never mixes them)
- Never invents missing values; flags missing inputs explicitly
- Guards against division by zero
- Preserves full source-page citations for every reported and calculated figure
"""

import re

try:
    from .data_normalizer import normalize_from_extractor, normalize_records
except ImportError:
    from data_normalizer import normalize_from_extractor, normalize_records


# Map common normalized metric names from Module 2 to canonical keys
METRIC_ALIASES = {
    "revenue": "revenue",
    "total_revenue": "revenue",
    "revenue_from_operations": "revenue",
    "operating_revenue": "revenue",
    "operating_profit": "operating_profit",
    "ebit": "operating_profit",
    "operating_income": "operating_profit",
    "operating_margin": "operating_margin",
    "operating_profit_margin": "operating_margin",
    "ebit_margin": "operating_margin",
    "employees": "employees",
    "employee_count": "employees",
    "headcount": "employees",
    "total_employees": "employees",
}

EXPECTED_UNITS = {
    "revenue": "INR Crore",
    "operating_profit": "INR Crore",
    "operating_margin": "%",
    "employees": "Employees",
}


def _extract_fy_number(fy_label):
    """Extract the 4-digit year integer from a normalized FY label like 'FY2025'."""
    if not isinstance(fy_label, str):
        return None
    match = re.fullmatch(r"FY(\d{4})", fy_label.strip().upper())
    return int(match.group(1)) if match else None


def _get_statement_type(record):
    """
    Determine whether a record is 'consolidated', 'standalone', or 'unspecified'.

    Checks explicit metadata fields first ('statement_type', 'basis', 'report_type',
    'accounting_basis', 'section', 'source') without silently guessing.
    """
    candidate_fields = (
        "statement_type",
        "basis",
        "report_type",
        "accounting_basis",
        "section",
        "source",
    )
    for field in candidate_fields:
        raw = record.get(field)
        if isinstance(raw, str):
            lowered = raw.strip().lower()
            has_consolidated = "consolidated" in lowered
            has_standalone = "standalone" in lowered
            if has_consolidated and not has_standalone:
                return "consolidated"
            if has_standalone and not has_consolidated:
                return "standalone"
    return "unspecified"


def _build_citation(record):
    """Extract a clean, traceable citation dictionary from a normalized record."""
    citation = {
        "company": record["company"],
        "financial_year": record["financial_year"],
        "metric": record["metric"],
        "page": record["page"],
        "source": record["source"],
        "value": record["value"],
        "unit": record["unit"],
    }
    for optional_key in (
        "original_value",
        "original_unit",
        "original_financial_year",
        "section",
    ):
        if optional_key in record:
            citation[optional_key] = record[optional_key]
    return citation


def calculate_revenue_growth(current_record, previous_record):
    """
    Calculate YoY Revenue Growth (%).

    Formula: ((Current Revenue - Previous Revenue) / Previous Revenue) * 100
    Returns (result_dict, error_reason).
    """
    if current_record is None or previous_record is None:
        return None, "Missing current or previous year revenue."

    prev_val = previous_record["value"]
    curr_val = current_record["value"]

    if prev_val == 0:
        return None, "Division by zero avoided: previous year revenue is 0."

    growth_pct = round(((curr_val - prev_val) / prev_val) * 100.0, 2)
    return {
        "value": growth_pct,
        "unit": "%",
        "method": "calculated",
        "previous_year": previous_record["financial_year"],
        "current_value": curr_val,
        "previous_value": prev_val,
        "citations": [
            _build_citation(previous_record),
            _build_citation(current_record),
        ],
    }, None


def calculate_operating_margin(reported_margin_record, operating_profit_record, revenue_record):
    """
    Return reported Operating Margin (%) if available; otherwise calculate it.

    Formula: (Operating Profit / Revenue) * 100
    Returns (result_dict, error_reason).
    """
    if reported_margin_record is not None:
        return {
            "value": round(reported_margin_record["value"], 2),
            "unit": "%",
            "method": "reported",
            "citations": [_build_citation(reported_margin_record)],
        }, None

    if operating_profit_record is None or revenue_record is None:
        missing = []
        if operating_profit_record is None:
            missing.append("operating_profit")
        if revenue_record is None:
            missing.append("revenue")
        return None, (
            "Reported operating_margin not found and cannot calculate; "
            f"missing: {', '.join(missing)}."
        )

    rev_val = revenue_record["value"]
    op_val = operating_profit_record["value"]

    if rev_val == 0:
        return None, "Division by zero avoided: revenue is 0."

    margin_pct = round((op_val / rev_val) * 100.0, 2)
    return {
        "value": margin_pct,
        "unit": "%",
        "method": "calculated",
        "operating_profit": op_val,
        "revenue": rev_val,
        "citations": [
            _build_citation(operating_profit_record),
            _build_citation(revenue_record),
        ],
    }, None


def calculate_headcount_change(current_record, previous_record):
    """
    Calculate YoY Headcount Change (%).

    Formula: ((Current Employees - Previous Employees) / Previous Employees) * 100
    Returns (result_dict, error_reason).
    """
    if current_record is None or previous_record is None:
        return None, "Missing current or previous year employee headcount."

    prev_val = previous_record["value"]
    curr_val = current_record["value"]

    if prev_val == 0:
        return None, "Division by zero avoided: previous year headcount is 0."

    change_pct = round(((curr_val - prev_val) / prev_val) * 100.0, 2)
    return {
        "value": change_pct,
        "unit": "%",
        "method": "calculated",
        "previous_year": previous_record["financial_year"],
        "current_value": curr_val,
        "previous_value": prev_val,
        "citations": [
            _build_citation(previous_record),
            _build_citation(current_record),
        ],
    }, None


def compare_companies(normalized_records):
    """
    Organize normalized financial records and compute cross-company comparisons.

    Args:
        normalized_records (list[dict]): Output from data_normalizer.normalize_records().

    Returns:
        dict: Structured comparison output ready for chart_generator.py and Streamlit.
    """
    if not isinstance(normalized_records, list):
        raise TypeError("Input to compare_companies must be a list of dictionaries.")

    warnings = []

    # Nested index: statement_type -> company -> financial_year -> canonical_metric -> record
    indexed = {}
    all_companies = set()
    all_years = set()

    for idx, record in enumerate(normalized_records):
        if not isinstance(record, dict):
            warnings.append(f"Skipped non-dictionary record at index {idx}.")
            continue

        raw_metric = record.get("metric", "")
        canonical_metric = METRIC_ALIASES.get(raw_metric)
        if canonical_metric is None:
            # Non-core metrics are ignored cleanly without failing the pipeline
            continue

        expected_unit = EXPECTED_UNITS[canonical_metric]
        if record.get("unit") != expected_unit:
            warnings.append(
                f"Skipped {record.get('company')} {record.get('financial_year')} "
                f"'{raw_metric}': expected unit '{expected_unit}', got '{record.get('unit')}'."
            )
            continue

        fy = record.get("financial_year")
        if _extract_fy_number(fy) is None:
            warnings.append(
                f"Skipped record at index {idx}: non-normalized financial year '{fy}'."
            )
            continue

        company = record["company"]
        stmt_type = _get_statement_type(record)

        all_companies.add(company)
        all_years.add(fy)

        stmt_bucket = indexed.setdefault(stmt_type, {})
        company_bucket = stmt_bucket.setdefault(company, {})
        fy_bucket = company_bucket.setdefault(fy, {})

        if canonical_metric in fy_bucket:
            warnings.append(
                f"Duplicate {stmt_type} record for {company} {fy} '{canonical_metric}' "
                f"(page {record.get('page')}); keeping first record (page {fy_bucket[canonical_metric].get('page')})."
            )
            continue

        fy_bucket[canonical_metric] = record

    statement_groups = {}

    for stmt_type, companies_map in sorted(indexed.items()):
        group_companies = sorted(companies_map.keys())
        group_years = sorted(
            {fy for fy_map in companies_map.values() for fy in fy_map.keys()},
            key=_extract_fy_number,
        )

        by_year = {}
        comparisons_by_year = {}
        missing_data_flags = []

        for fy in group_years:
            fy_num = _extract_fy_number(fy)
            prev_fy = f"FY{fy_num - 1}"

            by_year[fy] = {}
            comparisons_by_year[fy] = {
                "revenue": [],
                "operating_margin": [],
                "employees": [],
                "revenue_growth": [],
                "headcount_change": [],
            }

            for company in group_companies:
                curr_metrics = companies_map[company].get(fy, {})
                prev_metrics = companies_map[company].get(prev_fy, {})

                company_entry = {}

                # 1. Revenue (direct normalized metric)
                rev_rec = curr_metrics.get("revenue")
                if rev_rec is not None:
                    rev_data = {
                        "value": round(rev_rec["value"], 2),
                        "unit": rev_rec["unit"],
                        "method": "reported",
                        "citations": [_build_citation(rev_rec)],
                    }
                    company_entry["revenue"] = rev_data
                    comparisons_by_year[fy]["revenue"].append({
                        "company": company,
                        **rev_data,
                    })
                else:
                    missing_data_flags.append({
                        "company": company,
                        "financial_year": fy,
                        "statement_type": stmt_type,
                        "metric": "revenue",
                        "reason": f"Revenue not found in {stmt_type} records for {fy}.",
                    })

                # 2. Operating Margin (reported preferred, else calculated)
                op_margin_data, op_margin_err = calculate_operating_margin(
                    curr_metrics.get("operating_margin"),
                    curr_metrics.get("operating_profit"),
                    rev_rec,
                )
                if op_margin_data is not None:
                    company_entry["operating_margin"] = op_margin_data
                    comparisons_by_year[fy]["operating_margin"].append({
                        "company": company,
                        **op_margin_data,
                    })
                else:
                    missing_data_flags.append({
                        "company": company,
                        "financial_year": fy,
                        "statement_type": stmt_type,
                        "metric": "operating_margin",
                        "reason": op_margin_err,
                    })

                # 3. Employee Headcount (direct normalized metric)
                emp_rec = curr_metrics.get("employees")
                if emp_rec is not None:
                    emp_data = {
                        "value": round(emp_rec["value"], 2),
                        "unit": emp_rec["unit"],
                        "method": "reported",
                        "citations": [_build_citation(emp_rec)],
                    }
                    company_entry["employees"] = emp_data
                    comparisons_by_year[fy]["employees"].append({
                        "company": company,
                        **emp_data,
                    })
                else:
                    missing_data_flags.append({
                        "company": company,
                        "financial_year": fy,
                        "statement_type": stmt_type,
                        "metric": "employees",
                        "reason": f"Employee headcount not found in {stmt_type} records for {fy}.",
                    })

                # 4. Revenue Growth (YoY: requires consecutive previous year)
                prev_rev_rec = prev_metrics.get("revenue")
                rev_growth_data, rev_growth_err = calculate_revenue_growth(
                    rev_rec, prev_rev_rec
                )
                if rev_growth_data is not None:
                    company_entry["revenue_growth"] = rev_growth_data
                    comparisons_by_year[fy]["revenue_growth"].append({
                        "company": company,
                        **rev_growth_data,
                    })
                else:
                    missing_data_flags.append({
                        "company": company,
                        "financial_year": fy,
                        "statement_type": stmt_type,
                        "metric": "revenue_growth",
                        "reason": f"{rev_growth_err} (requires {prev_fy} and {fy}).",
                    })

                # 5. Headcount Change (YoY: requires consecutive previous year)
                prev_emp_rec = prev_metrics.get("employees")
                hc_change_data, hc_change_err = calculate_headcount_change(
                    emp_rec, prev_emp_rec
                )
                if hc_change_data is not None:
                    company_entry["headcount_change"] = hc_change_data
                    comparisons_by_year[fy]["headcount_change"].append({
                        "company": company,
                        **hc_change_data,
                    })
                else:
                    missing_data_flags.append({
                        "company": company,
                        "financial_year": fy,
                        "statement_type": stmt_type,
                        "metric": "headcount_change",
                        "reason": f"{hc_change_err} (requires {prev_fy} and {fy}).",
                    })

                by_year[fy][company] = company_entry

        statement_groups[stmt_type] = {
            "financial_years": group_years,
            "companies": group_companies,
            "by_year": by_year,
            "comparisons_by_year": comparisons_by_year,
            "missing_data_flags": missing_data_flags,
        }

    return {
        "statement_groups": statement_groups,
        "warnings": warnings,
        "summary": {
            "total_records_processed": len(normalized_records),
            "statement_types_found": sorted(statement_groups.keys()),
            "companies_found": sorted(all_companies),
            "financial_years_found": sorted(all_years, key=_extract_fy_number),
        },
    }


def compare_from_normalizer(valid_records):
    """
    Pass validated records through data_normalizer.normalize_records() and compare companies.

    Args:
        valid_records (list[dict]): Validated records from media_extractor.extract_metrics().

    Returns:
        dict: Comparison output along with normalized and rejected records.
    """
    normalized_records, norm_rejected = normalize_records(valid_records)
    comparison_results = compare_companies(normalized_records)
    return {
        "normalized_records": normalized_records,
        "normalization_rejected": norm_rejected,
        "comparison_results": comparison_results,
    }


def compare_from_evidence(financial_evidence):
    """
    Run media_extractor -> data_normalizer -> compare_companies end-to-end.

    Args:
        financial_evidence (list[dict]): Raw records from Module 2.

    Returns:
        dict: Intermediate outputs plus structured comparison_results.
    """
    norm_output = normalize_from_extractor(financial_evidence)
    comparison_results = compare_companies(norm_output["normalized_records"])
    return {
        **norm_output,
        "comparison_results": comparison_results,
    }


# Integration point:
# from module3.media_extractor import extract_metrics
# from module3.data_normalizer import normalize_records
# from module3.comparison import compare_companies, compare_from_evidence
#
# valid_records, extract_rejected = extract_metrics(module2_output)
# normalized_records, norm_rejected = normalize_records(valid_records)
# comparison_results = compare_companies(normalized_records)