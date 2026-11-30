"""
chart_generator.py

Generates Matplotlib comparison charts from the structured output of comparison.py.
No company financial data is hardcoded in this file.

Responsibilities:
- Generate Revenue comparison charts (INR Crore)
- Generate Operating Margin comparison charts (%)
- Generate Employee Headcount comparison charts (Employees)
- Generate Revenue Growth comparison charts (%) when historical YoY data exists
- Include clear titles, axis labels, value annotations, legends, and units
- Save charts as PNG files in a configurable output directory
- Attach source-page citation footnotes to every chart and return full citation metadata
"""

import os
import re

import matplotlib
matplotlib.use("Agg")  # Non-interactive backend for headless/Streamlit environments
import matplotlib.pyplot as plt

try:
    from .comparison import compare_companies, compare_from_evidence
except ImportError:
    from comparison import compare_companies, compare_from_evidence


CHART_SPECS = {
    "revenue": {
        "title": "Revenue Comparison",
        "ylabel": "Revenue (INR Crore)",
        "unit": "INR Crore",
        "value_format": "{:,.2f}",
        "color": "#1f77b4",
    },
    "operating_margin": {
        "title": "Operating Margin Comparison",
        "ylabel": "Operating Margin (%)",
        "unit": "%",
        "value_format": "{:.2f}%",
        "color": "#2ca02c",
    },
    "employees": {
        "title": "Employee Headcount Comparison",
        "ylabel": "Employees",
        "unit": "Employees",
        "value_format": "{:,.0f}",
        "color": "#ff7f0e",
    },
    "revenue_growth": {
        "title": "YoY Revenue Growth Comparison",
        "ylabel": "Revenue Growth (%)",
        "unit": "%",
        "value_format": "{:+.2f}%",
        "color": "#9467bd",
    },
}


def _sanitize_filename(text):
    """Convert arbitrary text into a safe lowercase filename segment."""
    return re.sub(r"[^a-zA-Z0-9_-]+", "_", str(text).strip().lower()).strip("_")


def _format_citation_footnote(entries):
    """
    Build a concise, human-readable page-citation footnote for plotted companies.
    Example: 'Sources: CompA (Annual Report, p. 12) | CompB (Annual Report, p. 30)'
    """
    parts = []
    for entry in entries:
        company = entry["company"]
        citations = entry.get("citations", [])
        if not citations:
            continue
        page_refs = []
        for cit in citations:
            source = cit.get("source", "Annual Report")
            page = cit.get("page", "?")
            fy = cit.get("financial_year", "")
            if len(citations) > 1 and fy:
                page_refs.append(f"{fy} p. {page}")
            else:
                page_refs.append(f"p. {page}")
        source_name = citations[0].get("source", "Annual Report")
        parts.append(f"{company} ({source_name}: {', '.join(page_refs)})")

    if not parts:
        return "Sources: Annual Reports (page metadata unavailable)"
    return "Sources: " + " | ".join(parts)


def _create_bar_chart(
    metric_key,
    entries,
    financial_year,
    statement_type,
    output_dir,
):
    """
    Create and save a single comparison bar chart for one metric, financial year,
    and statement type.

    Returns:
        dict | None: Metadata dictionary with file path and citations, or None if no data.
    """
    if not entries:
        return None

    spec = CHART_SPECS[metric_key]
    companies = [entry["company"] for entry in entries]
    values = [entry["value"] for entry in entries]

    # Collect full traceable citations for return metadata
    chart_citations = []
    for entry in entries:
        chart_citations.append({
            "company": entry["company"],
            "value": entry["value"],
            "unit": entry.get("unit", spec["unit"]),
            "method": entry.get("method", "reported"),
            "citations": entry.get("citations", []),
        })

    fig, ax = plt.subplots(figsize=(9, 5.5))

    # Color negative growth bars differently for visual clarity
    bar_colors = [
        "#d62728" if (metric_key == "revenue_growth" and val < 0) else spec["color"]
        for val in values
    ]

    bars = ax.bar(
        companies,
        values,
        color=bar_colors,
        width=0.55,
        edgecolor="#333333",
        linewidth=0.6,
        label=spec["ylabel"],
    )

    # Zero baseline for growth charts that may include negative values
    if metric_key == "revenue_growth":
        ax.axhline(0, color="#333333", linewidth=0.8)

    # Annotate each bar with its exact value
    max_abs = max((abs(v) for v in values), default=1.0) or 1.0
    offset = max_abs * 0.02
    for bar, val in zip(bars, values):
        label_text = spec["value_format"].format(val)
        y_pos = val + offset if val >= 0 else val - offset
        va = "bottom" if val >= 0 else "top"
        ax.text(
            bar.get_x() + bar.get_width() / 2.0,
            y_pos,
            label_text,
            ha="center",
            va=va,
            fontsize=9,
            fontweight="bold",
        )

    stmt_label = statement_type.capitalize()
    chart_title = f"{spec['title']} — {financial_year} ({stmt_label})"
    ax.set_title(chart_title, fontsize=13, fontweight="bold", pad=14)
    ax.set_xlabel("Company", fontsize=11)
    ax.set_ylabel(spec["ylabel"], fontsize=11)
    ax.grid(axis="y", linestyle="--", alpha=0.5)
    ax.set_axisbelow(True)
    ax.legend(loc="upper right", frameon=True)

    # Add headroom so bar annotations never clip the top/bottom border
    ymin, ymax = ax.get_ylim()
    margin = (ymax - ymin) * 0.15 if ymax != ymin else 1.0
    if ymin < 0:
        ax.set_ylim(ymin - margin, ymax + margin)
    else:
        ax.set_ylim(0, ymax + margin)

    # Add traceable source-page citation footnote at the bottom of the figure
    footnote = _format_citation_footnote(entries)
    fig.text(
        0.5,
        0.01,
        footnote,
        ha="center",
        va="bottom",
        fontsize=8,
        color="#444444",
        wrap=True,
    )

    plt.tight_layout(rect=[0, 0.06, 1, 1])

    os.makedirs(output_dir, exist_ok=True)
    filename = (
        f"{_sanitize_filename(metric_key)}_"
        f"{_sanitize_filename(financial_year)}_"
        f"{_sanitize_filename(statement_type)}.png"
    )
    filepath = os.path.join(output_dir, filename)
    fig.savefig(filepath, dpi=150)
    plt.close(fig)

    return {
        "chart_id": f"{metric_key}_{financial_year}_{statement_type}",
        "title": chart_title,
        "metric": metric_key,
        "financial_year": financial_year,
        "statement_type": statement_type,
        "unit": spec["unit"],
        "filepath": filepath,
        "companies": companies,
        "citations": chart_citations,
    }


def generate_charts(comparison_results, output_dir="outputs/charts"):
    """
    Generate all available financial comparison charts from comparison.py output.

    Generates charts for:
    - revenue
    - operating_margin
    - employees
    - revenue_growth (only when historical YoY data exists)

    Args:
        comparison_results (dict): Output returned by comparison.compare_companies().
        output_dir (str): Directory where PNG charts will be saved.

    Returns:
        dict: {
            "charts": list[dict],   # Metadata + file paths + citations for generated charts
            "skipped": list[dict],  # Charts skipped due to missing/insufficient data
        }
    """
    if not isinstance(comparison_results, dict) or "statement_groups" not in comparison_results:
        raise ValueError(
            "Input to generate_charts must be the structured dictionary returned by compare_companies()."
        )

    generated_charts = []
    skipped_charts = []

    statement_groups = comparison_results.get("statement_groups", {})

    for stmt_type, group_data in statement_groups.items():
        comparisons_by_year = group_data.get("comparisons_by_year", {})

        for fy, metrics_map in comparisons_by_year.items():
            for metric_key in ("revenue", "operating_margin", "employees", "revenue_growth"):
                entries = metrics_map.get(metric_key, [])
                if not entries:
                    skipped_charts.append({
                        "metric": metric_key,
                        "financial_year": fy,
                        "statement_type": stmt_type,
                        "reason": f"No {metric_key} data available for {fy} ({stmt_type}).",
                    })
                    continue

                chart_meta = _create_bar_chart(
                    metric_key=metric_key,
                    entries=entries,
                    financial_year=fy,
                    statement_type=stmt_type,
                    output_dir=output_dir,
                )
                if chart_meta is not None:
                    generated_charts.append(chart_meta)

    return {
        "charts": generated_charts,
        "skipped": skipped_charts,
    }


def generate_charts_from_records(normalized_records, output_dir="outputs/charts"):
    """
    Pass normalized records to comparison.compare_companies() and generate charts.

    Args:
        normalized_records (list[dict]): Output from data_normalizer.normalize_records().
        output_dir (str): Directory where PNG charts will be saved.

    Returns:
        dict: {"comparison_results": dict, "chart_output": dict}
    """
    comparison_results = compare_companies(normalized_records)
    chart_output = generate_charts(comparison_results, output_dir=output_dir)
    return {
        "comparison_results": comparison_results,
        "chart_output": chart_output,
    }


def generate_charts_from_evidence(financial_evidence, output_dir="outputs/charts"):
    """
    Run the full chain: media_extractor -> data_normalizer -> comparison -> chart_generator.

    Args:
        financial_evidence (list[dict]): Raw records from Module 2.
        output_dir (str): Directory where PNG charts will be saved.

    Returns:
        dict: Full outputs from every stage in the pipeline.
    """
    stage_outputs = compare_from_evidence(financial_evidence)
    chart_output = generate_charts(
        stage_outputs["comparison_results"],
        output_dir=output_dir,
    )
    return {
        **stage_outputs,
        "chart_output": chart_output,
    }


# Integration point:
# from module3.media_extractor import extract_metrics
# from module3.data_normalizer import normalize_records
# from module3.comparison import compare_companies
# from module3.chart_generator import generate_charts, generate_charts_from_evidence
#
# valid_records, extract_rejected = extract_metrics(module2_output)
# normalized_records, norm_rejected = normalize_records(valid_records)
# comparison_results = compare_companies(normalized_records)
# chart_output = generate_charts(comparison_results, output_dir="outputs/charts")