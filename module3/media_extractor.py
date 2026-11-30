"""
metric_extractor.py

Receives retrieved financial evidence from Module 2.
No company financial data is hardcoded in this file.

Expected record format:
{
    "company": "...",
    "financial_year": "...",
    "metric": "...",
    "value": ...,
    "unit": "...",
    "page": ...,
    "source": "..."
}
"""


REQUIRED_FIELDS = (
    "company",
    "financial_year",
    "metric",
    "value",
    "unit",
    "page",
    "source",
)

try:
    from .external_integration import adapt_part2_output, is_part2_chunk_item
except ImportError:
    from external_integration import adapt_part2_output, is_part2_chunk_item


def extract_metrics(financial_evidence):
    """
    Validate and standardize records received from Module 2.

    Supports both already-structured evidence dictionaries and raw Part 2
    retrieval outputs (`[(score, chunk_dict), ...]` or `[chunk_dict, ...]`).

    Args:
        financial_evidence (list[dict] | list[tuple]): Records or chunks returned by Module 2.

    Returns:
        tuple: (valid_records, rejected_records)
    """
    if not isinstance(financial_evidence, list):
        raise TypeError(
            "Module 2 output must be a list of financial record dictionaries."
        )

    if any(is_part2_chunk_item(item) for item in financial_evidence):
        financial_evidence = adapt_part2_output(financial_evidence)

    valid_records = []
    rejected_records = []

    for index, record in enumerate(financial_evidence):
        if not isinstance(record, dict):
            rejected_records.append({
                "index": index,
                "reason": "Record must be a dictionary.",
            })
            continue

        missing_fields = [
            field for field in REQUIRED_FIELDS if field not in record
        ]
        if missing_fields:
            rejected_records.append({
                "index": index,
                "reason": f"Missing fields: {missing_fields}",
                "record": record,
            })
            continue

        text_fields = (
            "company",
            "financial_year",
            "metric",
            "unit",
            "source",
        )
        invalid_text_fields = [
            field for field in text_fields
            if not isinstance(record[field], str) or not record[field].strip()
        ]
        if invalid_text_fields:
            rejected_records.append({
                "index": index,
                "reason": (
                    "These fields must be non-empty strings: "
                    f"{invalid_text_fields}"
                ),
                "record": record,
            })
            continue

        try:
            value = float(record["value"])
        except (TypeError, ValueError):
            rejected_records.append({
                "index": index,
                "reason": "Metric value must be numeric.",
                "record": record,
            })
            continue

        if value < 0:
            rejected_records.append({
                "index": index,
                "reason": "Metric value cannot be negative.",
                "record": record,
            })
            continue

        try:
            page = int(record["page"])
            if page < 1:
                raise ValueError
        except (TypeError, ValueError):
            rejected_records.append({
                "index": index,
                "reason": "Page must be a positive integer.",
                "record": record,
            })
            continue

        cleaned_record = {
            **record,
            "company": record["company"].strip(),
            "financial_year": record["financial_year"].strip(),
            "metric": record["metric"].strip().lower().replace(" ", "_"),
            "value": value,
            "unit": record["unit"].strip(),
            "page": page,
            "source": record["source"].strip(),
        }

        valid_records.append(cleaned_record)

    return valid_records, rejected_records


# Integration point:
# Module 2 should import this function and pass its retrieved records:
#
# from module3.media_extractor import extract_metrics
# valid_records, rejected_records = extract_metrics(module2_output)