"""
pipeline.py

End-to-end Module 3 integration pipeline:
1. media_extractor.extract_metrics(financial_evidence)
2. data_normalizer.normalize_records(valid_records)
3. comparison.compare_companies(normalized_records)
4. chart_generator.generate_charts(comparison_results, output_dir=output_dir)
"""

import argparse
import json

try:
    from .chart_generator import generate_charts
    from .comparison import compare_companies
    from .data_normalizer import normalize_records
    from .media_extractor import extract_metrics
except ImportError:
    from chart_generator import generate_charts
    from comparison import compare_companies
    from data_normalizer import normalize_records
    from media_extractor import extract_metrics


def run_module3_pipeline(financial_evidence, output_dir="outputs/charts"):
    """
    Execute the complete Module 3 pipeline from raw evidence to comparison charts.

    Args:
        financial_evidence (list[dict]): Retrieved financial evidence records from Module 2.
        output_dir (str): Directory where generated PNG charts are saved.

    Returns:
        dict: {
            "valid_records": list[dict],
            "normalized_records": list[dict],
            "rejected_records": {
                "extraction": list[dict],
                "normalization": list[dict],
            },
            "comparison_results": dict,
            "chart_output": dict,
        }
    """
    # Step 1: Extract and validate records from Module 2 output
    valid_records, extract_rejected = extract_metrics(financial_evidence)

    # Step 2: Normalize units and financial years
    normalized_records, norm_rejected = normalize_records(valid_records)

    # Step 3: Compare companies across matching financial years and statement types
    comparison_results = compare_companies(normalized_records)

    # Step 4: Generate PNG comparison charts with source-page citations
    chart_output = generate_charts(comparison_results, output_dir=output_dir)

    return {
        "valid_records": valid_records,
        "normalized_records": normalized_records,
        "rejected_records": {
            "extraction": extract_rejected,
            "normalization": norm_rejected,
        },
        "comparison_results": comparison_results,
        "chart_output": chart_output,
    }


def _main():
    parser = argparse.ArgumentParser(
        description="Run the Module 3 financial comparison and charting pipeline."
    )
    parser.add_argument(
        "--input",
        required=True,
        help="Path to a JSON file containing a list of financial evidence dictionaries.",
    )
    parser.add_argument(
        "--output-dir",
        default="outputs/charts",
        help="Directory to write generated PNG charts (default: outputs/charts).",
    )
    args = parser.parse_args()

    with open(args.input, "r", encoding="utf-8") as f:
        financial_evidence = json.load(f)

    result = run_module3_pipeline(financial_evidence, output_dir=args.output_dir)
    print(json.dumps({
        "valid_count": len(result["valid_records"]),
        "normalized_count": len(result["normalized_records"]),
        "rejected_extraction_count": len(result["rejected_records"]["extraction"]),
        "rejected_normalization_count": len(result["rejected_records"]["normalization"]),
        "charts_generated": [c["filepath"] for c in result["chart_output"]["charts"]],
        "charts_skipped": len(result["chart_output"]["skipped"]),
        "warnings": result["comparison_results"]["warnings"],
    }, indent=2))


if __name__ == "__main__":
    _main()
