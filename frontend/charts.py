"""Matplotlib comparison chart. One measure, so one colour; names label identity."""
from __future__ import annotations

import textwrap

from matplotlib.figure import Figure

from .comparison import Comparison, Point, format_value

SURFACE, INK, MUTED, GRID, BAR = "#fcfcfb", "#0b0b0b", "#52514e", "#e1e0d9", "#2a78d6"


def _safe(text: str) -> str:
    return text.replace("$", r"\$")  # stop Matplotlib reading '$' as math


def _tick(point: Point) -> str:
    year = f"FY {point.financial_year}" if point.financial_year else "FY not stated"
    page = f"p. {point.page}" if point.page else "no source page"
    return _safe("\n".join([textwrap.fill(point.company, 18), year, page]))


def build_figure(comparison: Comparison, sample: bool = False) -> Figure | None:
    """Return a figure, or None when there is nothing that can be drawn."""
    groups = list(comparison.unit_groups().items())
    if not groups:
        return None
    # With a single unit, companies without a value keep an empty labelled slot.
    if len(groups) == 1:
        unit, _ = groups[0]
        groups = [(unit, [p for p in comparison.points if p.plottable or p.value is None])]

    widths = [max(len(points), 1) for _, points in groups]
    figure = Figure(figsize=(max(8.0, 2.4 * sum(widths)), 5.0), facecolor=SURFACE,
                    layout="constrained")
    axes = figure.subplots(1, len(groups), squeeze=False,
                           gridspec_kw={"width_ratios": widths})[0]

    for axis, (unit, points) in zip(axes, groups):
        axis.set_facecolor(SURFACE)
        values = [p.value for p in points if p.value is not None]
        low, high = min(0.0, *values, 0.0), max(0.0, *values, 0.0)
        span = (high - low) or 1.0
        axis.set_ylim(low - (0.15 * span if low < 0 else 0), high + 0.18 * span)
        axis.set_xlim(-0.6, len(points) - 0.4)
        for x, point in enumerate(points):
            if point.value is None:
                axis.text(x, span * 0.04, point.status, ha="center", va="bottom",
                          color=MUTED, style="italic", fontsize=10)
                continue
            uncited = not point.cited
            axis.bar(x, point.value, width=0.5, color=SURFACE if uncited else BAR,
                     edgecolor=BAR, hatch="///" if uncited else None, linewidth=1.2, zorder=2)
            below = point.value < 0
            label = format_value(point.value) + (" (unsourced)" if uncited else "")
            axis.annotate(label, (x, point.value), xytext=(0, -5 if below else 5),
                          textcoords="offset points", ha="center",
                          va="top" if below else "bottom", color=INK, fontsize=10)
        axis.set_xticks(range(len(points)), [_tick(p) for p in points])
        axis.set_ylabel(_safe(unit), color=MUTED)
        axis.axhline(0, color=MUTED, linewidth=0.9, zorder=3)
        axis.yaxis.grid(True, color=GRID, linewidth=0.8, zorder=0)
        axis.tick_params(colors=MUTED, length=0)
        for spine in axis.spines.values():
            spine.set_visible(False)

    shown = {id(p) for _, points in groups for p in points}
    absent = [f"{p.company} ({p.status.lower() if p.value is None else 'no unit'})"
              for p in comparison.points if id(p) not in shown]
    if absent:
        figure.supxlabel(_safe("Not drawn: " + ", ".join(absent)), color=MUTED, fontsize=10)

    title = f"{comparison.metric} comparison"
    if len(groups) > 1:
        title += " - UNITS DIFFER: bar heights are not comparable across panels"
    elif len({p.financial_year for p in comparison.points if p.plottable}) > 1:
        title += " - FINANCIAL YEARS DIFFER"
    if sample:
        title = "SAMPLE DATA, NOT REAL FIGURES\n" + title
    figure.suptitle(_safe(title), color=INK, fontsize=12)
    return figure
