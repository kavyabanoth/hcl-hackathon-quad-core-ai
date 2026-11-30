"""Module 3 package: extraction, normalization, comparison, chart generation, and branch adapters."""

from .chart_generator import (
    generate_charts,
    generate_charts_from_evidence,
    generate_charts_from_records,
)
from .comparison import (
    calculate_headcount_change,
    calculate_operating_margin,
    calculate_revenue_growth,
    compare_companies,
    compare_from_evidence,
    compare_from_normalizer,
)
from .data_normalizer import (
    normalize_financial_year,
    normalize_from_extractor,
    normalize_records,
    normalize_unit_and_value,
)
from .external_integration import (
    adapt_part2_output,
    build_downstream_payload,
    load_chunks_jsonl,
    parse_part2_chunk,
)
from .media_extractor import extract_metrics
from .pipeline import run_from_part2_retriever, run_module3_pipeline

__all__ = [
    "extract_metrics",
    "normalize_financial_year",
    "normalize_unit_and_value",
    "normalize_records",
    "normalize_from_extractor",
    "calculate_revenue_growth",
    "calculate_operating_margin",
    "calculate_headcount_change",
    "compare_companies",
    "compare_from_normalizer",
    "compare_from_evidence",
    "generate_charts",
    "generate_charts_from_records",
    "generate_charts_from_evidence",
    "adapt_part2_output",
    "parse_part2_chunk",
    "load_chunks_jsonl",
    "build_downstream_payload",
    "run_module3_pipeline",
    "run_from_part2_retriever",
]
