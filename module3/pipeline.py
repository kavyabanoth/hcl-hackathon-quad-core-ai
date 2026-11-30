"""
pipeline.py

End-to-end Module 3 integration pipeline:
1. Optional Part 2 retrieval (`retrieve.search_all` / `.jsonl` chunks) -> `media_extractor.extract_metrics`
2. `data_normalizer.normalize_records`
3. `comparison.compare_companies`
4. `chart_generator.generate_charts`
5. Downstream handoff payload (`build_downstream_payload`) for Anusha / app / tests
"""

import argparse
import json

try:
    from .chart_generator import generate_charts
    from .comparison import compare_companies
    from .data_normalizer import normalize_records
    from .external_integration import build_downstream_payload, load_chunks_jsonl
    from .media_extractor import extract_metrics
except ImportError:
    from chart_generator import generate_charts
    from comparison import compare_companies
    from data_normalizer import normalize_records
    from external_integration import build_downstream_payload, load_chunks_jsonl
    from media_extractor import extract_metrics


def run_module3_pipeline(
    financial_evidence,
    output_dir="outputs/charts",
    downstream_json_path=None,
):
    """
    Execute the complete Module 3 pipeline from Module 2 output to comparison charts
    and downstream handoff payload.

    Args:
        financial_evidence (list[dict] | list[tuple]): Structured records or Part 2 retrieval
            output (`[(score, chunk), ...]` or `[chunk, ...]`).
        output_dir (str): Directory where generated PNG charts are saved.
        downstream_json_path (str | None): Optional path to write the JSON payload for
            downstream consumers.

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
            "downstream_payload": dict,
        }
    """
    # Step 1: Extract and validate records from Module 2 output (auto-adapts Part 2 chunks)
    valid_records, extract_rejected = extract_metrics(financial_evidence)

    # Step 2: Normalize units and financial years
    normalized_records, norm_rejected = normalize_records(valid_records)

    # Step 3: Compare companies across matching financial years and statement types
    comparison_results = compare_companies(normalized_records)

    # Step 4: Generate PNG comparison charts with source-page citations
    chart_output = generate_charts(comparison_results, output_dir=output_dir)

    result = {
        "valid_records": valid_records,
        "normalized_records": normalized_records,
        "rejected_records": {
            "extraction": extract_rejected,
            "normalization": norm_rejected,
        },
        "comparison_results": comparison_results,
        "chart_output": chart_output,
    }

    # Step 5: Package clean downstream handoff payload
    result["downstream_payload"] = build_downstream_payload(
        result,
        json_output_path=downstream_json_path,
    )
    return result


def run_from_part2_retriever(
    query,
    retrieve_fn=None,
    k=4,
    output_dir="outputs/charts",
    downstream_json_path=None,
):
    """
    Run Part 2 retrieval (`retrieve.search_all`) and feed its output directly into
    `run_module3_pipeline()`.

    Args:
        query (str): User query passed to Part 2's retriever.
        retrieve_fn (callable | None): Optional retrieval callable matching
            `search_all(q, k=...) -> [(score, chunk), ...]`. If omitted, imports
            `retrieve.search_all` from the repository root / PYTHONPATH.
        k (int): Number of results per target company.
        output_dir (str): Directory where generated PNG charts are saved.
        downstream_json_path (str | None): Optional JSON output path for downstream branch.
    """
    if retrieve_fn is None:
        try:
            from retrieve import search_all
        except ImportError as exc:
            raise ImportError(
                "Part 2 `retrieve.py` could not be imported. Ensure the "
                "`part2-retrieval-answering` module is available on PYTHONPATH or "
                "pass `retrieve_fn` explicitly."
            ) from exc
        retrieve_fn = search_all

    retrieval_results = retrieve_fn(query, k=k)
    return run_module3_pipeline(
        retrieval_results,
        output_dir=output_dir,
        downstream_json_path=downstream_json_path,
    )


def _main():
    parser = argparse.ArgumentParser(
        description="Run the Module 3 financial comparison and charting pipeline."
    )
    parser.add_argument(
        "--input",
        required=True,
        help="Path to a JSON or Part 2 JSONL file containing evidence records or chunks.",
    )
    parser.add_argument(
        "--output-dir",
        default="outputs/charts",
        help="Directory to write generated PNG charts (default: outputs/charts).",
    )
    parser.add_argument(
        "--export-json",
        default=None,
        help="Optional path to write the downstream JSON payload.",
    )
    args = parser.parse_args()

    if args.input.lower().endswith(".jsonl"):
        financial_evidence = load_chunks_jsonl(args.input)
    else:
        with open(args.input, "r", encoding="utf-8") as f:
            financial_evidence = json.load(f)

    result = run_module3_pipeline(
        financial_evidence,
        output_dir=args.output_dir,
        downstream_json_path=args.export_json,
    )
    print(json.dumps({
        "valid_count": len(result["valid_records"]),
        "normalized_count": len(result["normalized_records"]),
        "rejected_extraction_count": len(result["rejected_records"]["extraction"]),
        "rejected_normalization_count": len(result["rejected_records"]["normalization"]),
        "charts_generated": [c["filepath"] for c in result["chart_output"]["charts"]],
        "charts_skipped": len(result["chart_output"]["skipped"]),
        "warnings": result["comparison_results"]["warnings"],
        "exported_json": args.export_json,
    }, indent=2))


if __name__ == "__main__":
    _main()
