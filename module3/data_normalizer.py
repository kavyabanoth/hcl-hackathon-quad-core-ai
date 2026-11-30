"""
data_normalizer.py

Normalizes validated financial records received from metric_extractor.py.
No company financial data is hardcoded in this file.

Responsibilities:
- Normalize monetary units to "INR Crore"
- Normalize headcount units to "Employees"
- Normalize percentage units to "%"
- Standardize financial year labels to "FYXXXX" (e.g., "FY2025")
- Reject unknown or ambiguous units and financial-year formats instead of guessing
- Preserve all original metadata and source-page citations
"""

import re

try:
    from .media_extractor import extract_metrics
except ImportError:
    from media_extractor import extract_metrics


# Explicit unit conversion maps: normalized lowercase key -> (standard_unit, multiplier)
MONETARY_UNIT_MAP = {
    "inr crore": ("INR Crore", 1.0),
    "inr crores": ("INR Crore", 1.0),
    "inr cr": ("INR Crore", 1.0),
    "rs crore": ("INR Crore", 1.0),
    "rs. crore": ("INR Crore", 1.0),
    "rs crores": ("INR Crore", 1.0),
    "rs. crores": ("INR Crore", 1.0),
    "₹ crore": ("INR Crore", 1.0),
    "₹ crores": ("INR Crore", 1.0),
    "crore": ("INR Crore", 1.0),
    "crores": ("INR Crore", 1.0),
    "inr lakh": ("INR Crore", 0.01),
    "inr lakhs": ("INR Crore", 0.01),
    "rs lakh": ("INR Crore", 0.01),
    "rs. lakh": ("INR Crore", 0.01),
    "rs lakhs": ("INR Crore", 0.01),
    "rs. lakhs": ("INR Crore", 0.01),
    "₹ lakh": ("INR Crore", 0.01),
    "₹ lakhs": ("INR Crore", 0.01),
    "lakh": ("INR Crore", 0.01),
    "lakhs": ("INR Crore", 0.01),
    "inr million": ("INR Crore", 0.1),
    "inr millions": ("INR Crore", 0.1),
    "rs million": ("INR Crore", 0.1),
    "rs. million": ("INR Crore", 0.1),
    "rs millions": ("INR Crore", 0.1),
    "rs. millions": ("INR Crore", 0.1),
    "₹ million": ("INR Crore", 0.1),
    "₹ millions": ("INR Crore", 0.1),
    "inr billion": ("INR Crore", 100.0),
    "inr billions": ("INR Crore", 100.0),
    "rs billion": ("INR Crore", 100.0),
    "rs. billion": ("INR Crore", 100.0),
    "rs billions": ("INR Crore", 100.0),
    "rs. billions": ("INR Crore", 100.0),
    "₹ billion": ("INR Crore", 100.0),
    "₹ billions": ("INR Crore", 100.0),
}

HEADCOUNT_UNIT_MAP = {
    "employees": ("Employees", 1.0),
    "employee": ("Employees", 1.0),
    "headcount": ("Employees", 1.0),
    "individuals": ("Employees", 1.0),
    "employees in thousands": ("Employees", 1000.0),
    "employees (in thousands)": ("Employees", 1000.0),
    "thousand employees": ("Employees", 1000.0),
    "thousands of employees": ("Employees", 1000.0),
}

PERCENTAGE_UNIT_MAP = {
    "%": ("%", 1.0),
    "percent": ("%", 1.0),
    "percentage": ("%", 1.0),
    "pct": ("%", 1.0),
}

UNIT_CONVERSION_MAP = {
    **MONETARY_UNIT_MAP,
    **HEADCOUNT_UNIT_MAP,
    **PERCENTAGE_UNIT_MAP,
}


def normalize_financial_year(fy_label):
    """
    Standardize a financial year label to 'FYXXXX' format (e.g., 'FY2025').

    Supported explicit formats:
    - 'FY2025', 'FY 2025', 'FY-2025' -> 'FY2025'
    - 'FY25', 'FY 25', 'FY-25' -> 'FY2025'
    - '2024-25', '2024-2025', 'FY2024-25', 'FY 2024-2025' -> 'FY2025'

    Ambiguous formats (such as a bare '2025' without 'FY' or a non-consecutive
    year range like '2023-25') return None so the record is rejected rather
    than guessed.

    Args:
        fy_label (str): Raw financial year string.

    Returns:
        str | None: Normalized financial year string or None if invalid/ambiguous.
    """
    if not isinstance(fy_label, str) or not fy_label.strip():
        return None

    cleaned = re.sub(r"\s+", " ", fy_label.strip().upper())

    # Pattern 1: FY2025, FY 2025, FY-2025
    match_full_fy = re.fullmatch(r"FY[\s-]?(\d{4})", cleaned)
    if match_full_fy:
        return f"FY{match_full_fy.group(1)}"

    # Pattern 2: FY25, FY 25, FY-25 (maps 2-digit year to 20XX)
    match_short_fy = re.fullmatch(r"FY[\s-]?(\d{2})", cleaned)
    if match_short_fy:
        return f"FY20{match_short_fy.group(1)}"

    # Pattern 3: 2024-25, 2024-2025, FY2024-25, FY 2024-2025
    match_range = re.fullmatch(r"(?:FY[\s-]?)?(\d{4})\s*[-/]\s*(\d{2}|\d{4})", cleaned)
    if match_range:
        start_year = int(match_range.group(1))
        end_part = match_range.group(2)
        if len(end_part) == 2:
            century = (start_year // 100) * 100
            end_year = century + int(end_part)
            if end_year < start_year:
                end_year += 100
        else:
            end_year = int(end_part)

        # Must be a consecutive 1-year financial period
        if end_year == start_year + 1:
            return f"FY{end_year}"
        return None

    return None


def normalize_unit_and_value(value, unit):
    """
    Convert a numeric value to its standard unit using explicit conversion factors.

    Args:
        value (int | float): Numeric metric value.
        unit (str): Raw unit string.

    Returns:
        tuple[float, str] | tuple[None, None]: (normalized_value, standard_unit)
        or (None, None) if the unit is unknown or ambiguous.
    """
    if not isinstance(unit, str) or not unit.strip():
        return None, None

    normalized_unit_key = re.sub(r"\s+", " ", unit.strip().lower())
    mapping = UNIT_CONVERSION_MAP.get(normalized_unit_key)
    if mapping is None:
        return None, None

    standard_unit, multiplier = mapping
    normalized_value = round(float(value) * multiplier, 4)
    return normalized_value, standard_unit


def normalize_records(valid_records):
    """
    Normalize validated financial records from metric_extractor.py.

    Args:
        valid_records (list[dict]): Validated records from extract_metrics().

    Returns:
        tuple[list[dict], list[dict]]: (normalized_records, rejected_records)
    """
    if not isinstance(valid_records, list):
        raise TypeError("Input to normalize_records must be a list of dictionaries.")

    normalized_records = []
    rejected_records = []

    for index, record in enumerate(valid_records):
        if not isinstance(record, dict):
            rejected_records.append({
                "index": index,
                "reason": "Record must be a dictionary.",
            })
            continue

        raw_fy = record.get("financial_year")
        raw_unit = record.get("unit")
        raw_value = record.get("value")

        normalized_fy = normalize_financial_year(raw_fy)
        if normalized_fy is None:
            rejected_records.append({
                "index": index,
                "reason": f"Ambiguous or unsupported financial year format: '{raw_fy}'.",
                "record": record,
            })
            continue

        try:
            numeric_value = float(raw_value)
        except (TypeError, ValueError):
            rejected_records.append({
                "index": index,
                "reason": f"Non-numeric value encountered during normalization: '{raw_value}'.",
                "record": record,
            })
            continue

        normalized_value, standard_unit = normalize_unit_and_value(
            numeric_value, raw_unit
        )
        if standard_unit is None:
            rejected_records.append({
                "index": index,
                "reason": f"Unknown or ambiguous unit (not converted): '{raw_unit}'.",
                "record": record,
            })
            continue

        # Preserve all original fields and citations, plus record original values for traceability
        normalized_record = {
            **record,
            "financial_year": normalized_fy,
            "value": normalized_value,
            "unit": standard_unit,
            "original_financial_year": raw_fy,
            "original_value": numeric_value,
            "original_unit": raw_unit,
        }
        normalized_records.append(normalized_record)

    return normalized_records, rejected_records


def normalize_from_extractor(financial_evidence):
    """
    Run media_extractor.extract_metrics() and pass its valid records to normalize_records().

    Args:
        financial_evidence (list[dict]): Raw records from Module 2.

    Returns:
        dict: {
            "valid_records": list[dict],
            "normalized_records": list[dict],
            "extract_rejected": list[dict],
            "normalization_rejected": list[dict],
        }
    """
    valid_records, extract_rejected = extract_metrics(financial_evidence)
    normalized_records, norm_rejected = normalize_records(valid_records)
    return {
        "valid_records": valid_records,
        "normalized_records": normalized_records,
        "extract_rejected": extract_rejected,
        "normalization_rejected": norm_rejected,
    }


# Integration point:
# from module3.media_extractor import extract_metrics
# from module3.data_normalizer import normalize_records, normalize_from_extractor
#
# valid_records, extract_rejected = extract_metrics(module2_output)
# normalized_records, norm_rejected = normalize_records(valid_records)