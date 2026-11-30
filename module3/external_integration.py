"""
external_integration.py

Adapters for integrating Module 3 with external branches:
1. Upstream (Part 2 - `part2-retrieval-answering` / `retrieve.py`):
   Converts retrieved BM25 chunk results `[(score, chunk_dict), ...]` or raw
   chunk dictionaries into structured financial evidence records expected by
   `media_extractor.extract_metrics()`.
2. Downstream (Testing / App - `Anusha` branch):
   Formats and optionally exports a JSON-serializable handoff payload
   containing comparison tables, generated chart paths, citations, warnings,
   and missing-data flags.
"""

import json
import os
import re


_MONETARY_PATTERN = re.compile(
    r"\b(?P<metric>revenue from operations|total revenue|operating revenue|revenue|"
    r"operating profit|operating income|ebit(?!\s+margin))\b"
    r"(?P<between>[^.\d]{0,45}?)"
    r"(?:rs\.?|inr|₹)?\s*"
    r"(?P<value>[\d,]+(?:\.\d+)?)\s*"
    r"(?P<unit>crores?|lakhs?|millions?|billions?|cr)\b",
    re.IGNORECASE,
)

_PERCENT_PATTERN = re.compile(
    r"\b(?P<metric>operating profit margin|operating margin|ebit margin|"
    r"attrition rate|attrition)\b"
    r"(?P<between>[^.\d]{0,45}?)"
    r"(?P<value>[\d,]+(?:\.\d+)?)\s*"
    r"(?P<unit>%|percent|percentage|pct)\b",
    re.IGNORECASE,
)

_HEADCOUNT_PATTERN = re.compile(
    r"(?:"
    r"\b(?P<metric>total number of employees|employee headcount|total employees|headcount|employees)\b"
    r"(?P<between>[^.\d]{0,35}?)"
    r"(?:was|were|stood at|of|at|is|:)\s*"
    r"(?P<value>[\d,]+(?:\.\d+)?)"
    r"(?:\s*(?P<scale>thousands?))?"
    r"|"
    r"(?P<value_pre>[\d,]+(?:\.\d+)?)\s*(?P<scale_pre>thousands?\s+of|thousand)?\s*"
    r"(?P<metric_pre>employees|headcount)\b"
    r")",
    re.IGNORECASE,
)

_METRIC_NAME_MAP = {
    "revenue from operations": "revenue_from_operations",
    "total revenue": "total_revenue",
    "operating revenue": "operating_revenue",
    "revenue": "revenue",
    "operating profit": "operating_profit",
    "operating income": "operating_income",
    "ebit": "ebit",
    "operating profit margin": "operating_profit_margin",
    "operating margin": "operating_margin",
    "ebit margin": "ebit_margin",
    "attrition rate": "attrition_rate",
    "attrition": "attrition_rate",
    "total number of employees": "employees",
    "employee headcount": "employees",
    "total employees": "employees",
    "headcount": "employees",
    "employees": "employees",
}


def is_part2_chunk_item(item):
    """
    Return True if `item` looks like a Part 2 retrieval result (`(score, chunk)`
    or a raw chunk dict containing `'text'` without structured `'metric'`/`'value'`).
    """
    if isinstance(item, (tuple, list)) and len(item) == 2 and isinstance(item[1], dict):
        chunk = item[1]
        return "text" in chunk and "metric" not in chunk
    if isinstance(item, dict):
        return (
            "text" in item
            and "metric" not in item
            and ("pdf_page" in item or "fy" in item or "source_file" in item)
        )
    return False


def _detect_statement_type(text, chunk=None):
    """Detect explicit consolidated vs standalone basis without guessing."""
    candidates = []
    if isinstance(chunk, dict):
        for key in ("statement_type", "basis", "report_type", "section", "source_file"):
            if isinstance(chunk.get(key), str):
                candidates.append(chunk[key])
    if isinstance(text, str):
        candidates.append(text)

    combined = " ".join(candidates).lower()
    has_consolidated = "consolidated" in combined
    has_standalone = "standalone" in combined
    if has_consolidated and not has_standalone:
        return "consolidated"
    if has_standalone and not has_consolidated:
        return "standalone"
    return None


def _parse_numeric_string(raw_num):
    return float(raw_num.replace(",", ""))


def parse_part2_chunk(chunk, score=None):
    """
    Convert a single Part 2 chunk dictionary into structured evidence records
    compatible with `media_extractor.extract_metrics()`.

    Args:
        chunk (dict): Dict from Part 2 (`company`, `fy`, `source_file`, `pdf_page`, `text`, ...).
        score (float | None): Optional BM25 relevance score from `retrieve.search_all()`.

    Returns:
        list[dict]: Zero or more structured financial evidence records.
    """
    if not isinstance(chunk, dict):
        return []

    company = chunk.get("company")
    fy = chunk.get("financial_year") or chunk.get("fy")
    page = chunk.get("page") if chunk.get("page") is not None else chunk.get("pdf_page")
    source_file = chunk.get("source") or chunk.get("source_file") or "Annual Report"
    text = chunk.get("text", "")

    if not isinstance(text, str) or not text.strip():
        return []

    stmt_type = _detect_statement_type(text, chunk)
    source_label = f"{source_file} ({stmt_type})" if stmt_type else str(source_file)

    base_metadata = {
        "company": company,
        "financial_year": fy,
        "page": page,
        "source": source_label,
    }
    if stmt_type:
        base_metadata["statement_type"] = stmt_type
    if chunk.get("printed_page") is not None:
        base_metadata["printed_page"] = chunk["printed_page"]
    if score is not None:
        base_metadata["retrieval_score"] = float(score)

    extracted = []
    seen_metrics = set()

    # Split into sentences so "compared with X last year" doesn't create duplicate metrics
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]

    for sentence in sentences:
        for match in _MONETARY_PATTERN.finditer(sentence):
            raw_metric = match.group("metric").strip().lower()
            canonical = _METRIC_NAME_MAP.get(raw_metric, raw_metric.replace(" ", "_"))
            if canonical in seen_metrics:
                continue
            seen_metrics.add(canonical)
            extracted.append({
                **base_metadata,
                "metric": canonical,
                "value": _parse_numeric_string(match.group("value")),
                "unit": match.group("unit").strip(),
            })

        for match in _PERCENT_PATTERN.finditer(sentence):
            raw_metric = match.group("metric").strip().lower()
            canonical = _METRIC_NAME_MAP.get(raw_metric, raw_metric.replace(" ", "_"))
            if canonical in seen_metrics:
                continue
            seen_metrics.add(canonical)
            extracted.append({
                **base_metadata,
                "metric": canonical,
                "value": _parse_numeric_string(match.group("value")),
                "unit": match.group("unit").strip(),
            })

        for match in _HEADCOUNT_PATTERN.finditer(sentence):
            if match.group("metric"):
                raw_metric = match.group("metric").strip().lower()
                raw_val = match.group("value")
                scale = match.group("scale")
            else:
                raw_metric = match.group("metric_pre").strip().lower()
                raw_val = match.group("value_pre")
                scale = match.group("scale_pre")

            canonical = _METRIC_NAME_MAP.get(raw_metric, "employees")
            if canonical in seen_metrics:
                continue
            seen_metrics.add(canonical)
            unit = "Employees in thousands" if scale else "Employees"
            extracted.append({
                **base_metadata,
                "metric": canonical,
                "value": _parse_numeric_string(raw_val),
                "unit": unit,
            })

    return extracted


def adapt_part2_output(retrieval_results):
    """
    Normalize mixed or Part 2 retrieval outputs into a flat list of evidence dicts
    ready for `media_extractor.extract_metrics()`.

    Supports:
    - `[(score, chunk_dict), ...]` from `part2-retrieval-answering/retrieve.py:search_all`
    - `[chunk_dict, ...]` raw chunk dictionaries
    - `[structured_record, ...]` already matching `extract_metrics()` schema
    """
    if not isinstance(retrieval_results, list):
        raise TypeError("Part 2 retrieval output must be a list.")

    evidence_records = []
    for item in retrieval_results:
        if isinstance(item, (tuple, list)) and len(item) == 2 and isinstance(item[1], dict):
            score, chunk = item
            if "metric" in chunk:
                evidence_records.append(chunk)
            else:
                evidence_records.extend(parse_part2_chunk(chunk, score=score))
        elif is_part2_chunk_item(item):
            evidence_records.extend(parse_part2_chunk(item))
        else:
            evidence_records.append(item)

    return evidence_records


def load_chunks_jsonl(jsonl_path):
    """Load chunk dictionaries from a Part 2 `.jsonl` file (e.g., `tests/sample_chunks.jsonl`)."""
    records = []
    with open(jsonl_path, "r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def build_downstream_payload(pipeline_result, json_output_path=None):
    """
    Package Module 3 pipeline output into a clean, JSON-serializable handoff payload
    for downstream consumers (e.g., Anusha's testing/app branch).

    Args:
        pipeline_result (dict): Return value of `module3.pipeline.run_module3_pipeline()`.
        json_output_path (str | None): Optional file path to save the JSON payload.

    Returns:
        dict: Structured downstream payload with summary, comparisons, charts, citations,
              missing_data_flags, warnings, and rejected_records.
    """
    comparison_results = pipeline_result.get("comparison_results", {})
    chart_output = pipeline_result.get("chart_output", {})
    statement_groups = comparison_results.get("statement_groups", {})

    missing_data_flags = []
    for stmt_type, group_data in statement_groups.items():
        for flag in group_data.get("missing_data_flags", []):
            missing_data_flags.append({
                "statement_type": stmt_type,
                **flag,
            })

    # Collect deduplicated citations across generated charts and comparisons
    citations_seen = set()
    citations = []
    for chart in chart_output.get("charts", []):
        for entry in chart.get("citations", []):
            for cit in entry.get("citations", []):
                key = (
                    cit.get("company"),
                    cit.get("financial_year"),
                    cit.get("metric"),
                    cit.get("page"),
                    cit.get("source"),
                )
                if key not in citations_seen:
                    citations_seen.add(key)
                    citations.append(cit)

    payload = {
        "module": "module3",
        "summary": comparison_results.get("summary", {}),
        "comparisons": statement_groups,
        "charts": chart_output.get("charts", []),
        "skipped_charts": chart_output.get("skipped", []),
        "citations": citations,
        "missing_data_flags": missing_data_flags,
        "warnings": comparison_results.get("warnings", []),
        "rejected_records": pipeline_result.get("rejected_records", {}),
    }

    if json_output_path:
        parent_dir = os.path.dirname(json_output_path)
        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)
        with open(json_output_path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)

    return payload
