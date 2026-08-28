"""Inline SVG chart generation.

Charts are emitted as SVG markup and inlined directly into the report HTML.
That buys three things that matter for print-quality PDF output:

* vector output, so charts stay sharp at any zoom and at 300 dpi
* no binary rendering dependency and no temp image files in the batch loop
* deterministic markup, which lets the validator diff a report byte for byte

Every helper returns a string of SVG. Coordinates are rounded so repeated runs
produce identical output.

One sizing rule matters: each chart's viewBox width is set to the CSS pixel
width of the column it sits in (inches x 96), so one SVG user unit renders as
one CSS pixel. Get this wrong and the browser scales the whole drawing, which
silently shrinks every label — the axis text ends up at 4pt and unreadable in
print. The column widths come from `.split > .col-narrow` and the page padding
in styles.css.j2.
"""

from __future__ import annotations

import math
from html import escape

from .brands import ASSET_SHORT, Brand
from .formatting import money0, pct
from .metrics import AllocationRow, QuarterReturn, SeriesPoint

# Column widths in CSS pixels, derived from the stylesheet:
#   content width      = 8.5in - 2 x 0.62in page padding      = 7.26in = 697px
#   chart frame inner  = content - 2 x 0.06in frame padding    = 7.14in = 685px
#   narrow column      = 2.35in                                =         226px
#   wide column inner  = 7.26 - 2.35 - 0.22 gap - 0.12 padding = 4.57in = 438px
WIDTH_FULL = 685
WIDTH_NARROW = 226
WIDTH_WIDE = 438


def _r(value: float) -> float:
    return round(value, 2)


def _nice_ticks(low: float, high: float, count: int = 4) -> list[float]:
    """Axis ticks on human-readable round numbers spanning [low, high]."""
    if high <= low:
        high = low + 1
    raw_step = (high - low) / count
    magnitude = 10 ** math.floor(math.log10(raw_step))
    for multiple in (1, 2, 2.5, 5, 10):
        step = magnitude * multiple
        if step >= raw_step:
            break
    start = math.floor(low / step) * step
    ticks = []
    value = start
    while value <= high + step * 0.5:
        ticks.append(round(value, 6))
        value += step
    return ticks


def _svg_open(width: int, height: int, title: str, brand: Brand) -> str:
    return (
        f'<svg class="chart" role="img" aria-label="{escape(title)}" '
        f'viewBox="0 0 {width} {height}" width="100%" height="{height}" '
        f'xmlns="http://www.w3.org/2000/svg" font-family="{brand.font_body}">'
        f"<title>{escape(title)}</title>"
    )


def _text(x: float, y: float, content: str, size: float, fill: str, anchor: str = "start", weight: str = "400") -> str:
    return (
        f'<text x="{_r(x)}" y="{_r(y)}" font-size="{size}" fill="{fill}" '
        f'text-anchor="{anchor}" font-weight="{weight}">{escape(content)}</text>'
    )


def growth_chart(points: list[SeriesPoint], brand: Brand, width: int = WIDTH_FULL, height: int = 240) -> str:
    """Trailing-12-month portfolio value against the blended benchmark."""
    if len(points) < 2:
        return ""

    left, right, top, bottom = 68, 14, 18, 30
    plot_w = width - left - right
    plot_h = height - top - bottom

    values = [p.portfolio for p in points] + [p.benchmark for p in points]
    pad = (max(values) - min(values)) * 0.12 or max(values) * 0.05
    ticks = _nice_ticks(min(values) - pad, max(values) + pad)
    y_low, y_high = ticks[0], ticks[-1]

    def x_at(i: int) -> float:
        return left + plot_w * i / (len(points) - 1)

    def y_at(v: float) -> float:
        return top + plot_h * (1 - (v - y_low) / (y_high - y_low))

    parts = [_svg_open(width, height, "Portfolio value versus blended benchmark, trailing twelve months", brand)]

    for tick in ticks:
        y = y_at(tick)
        parts.append(
            f'<line x1="{left}" y1="{_r(y)}" x2="{left + plot_w}" y2="{_r(y)}" '
            f'stroke="{brand.palette["grid"]}" stroke-width="0.7"/>'
        )
        parts.append(_text(left - 8, _r(y) + 3.2, money0(tick), 8.5, brand.palette["muted"], anchor="end"))

    portfolio_pts = " ".join(f"{_r(x_at(i))},{_r(y_at(p.portfolio))}" for i, p in enumerate(points))
    benchmark_pts = " ".join(f"{_r(x_at(i))},{_r(y_at(p.benchmark))}" for i, p in enumerate(points))

    parts.append(
        f'<polygon points="{left},{_r(top + plot_h)} {portfolio_pts} {_r(left + plot_w)},{_r(top + plot_h)}" '
        f'fill="{brand.palette["navy"]}" fill-opacity="0.07"/>'
    )
    parts.append(
        f'<polyline points="{benchmark_pts}" fill="none" stroke="{brand.palette["gold"]}" '
        f'stroke-width="1.6" stroke-dasharray="4 3" stroke-linejoin="round"/>'
    )
    parts.append(
        f'<polyline points="{portfolio_pts}" fill="none" stroke="{brand.palette["navy"]}" '
        f'stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>'
    )

    last = points[-1]
    parts.append(
        f'<circle cx="{_r(x_at(len(points) - 1))}" cy="{_r(y_at(last.portfolio))}" r="3" '
        f'fill="{brand.palette["navy"]}"/>'
    )

    step = max(1, (len(points) - 1) // 6)
    for i, point in enumerate(points):
        if i % step == 0 or i == len(points) - 1:
            parts.append(_text(x_at(i), height - 10, point.label, 8.5, brand.palette["muted"], anchor="middle"))

    parts.append(
        f'<line x1="{left}" y1="{_r(top + plot_h)}" x2="{left + plot_w}" y2="{_r(top + plot_h)}" '
        f'stroke="{brand.palette["rule"]}" stroke-width="0.9"/>'
    )
    parts.append("</svg>")
    return "".join(parts)


def donut_chart(rows: list[AllocationRow], total_label: str, brand: Brand, size: int = WIDTH_NARROW) -> str:
    """Asset allocation ring with the portfolio total in the centre."""
    if not rows:
        return ""

    radius = size / 2 - 6
    inner = radius * 0.62
    cx = cy = size / 2
    gap_deg = 1.2
    angle = -90.0

    parts = [_svg_open(size, size, "Asset allocation by market value", brand)]
    for row in rows:
        sweep = row.actual_pct * 3.6
        if sweep <= 0:
            continue
        start = angle + gap_deg / 2
        end = angle + sweep - gap_deg / 2
        if end <= start:
            end = start + 0.2
        large = 1 if (end - start) > 180 else 0

        sx = cx + radius * math.cos(math.radians(start))
        sy = cy + radius * math.sin(math.radians(start))
        ex = cx + radius * math.cos(math.radians(end))
        ey = cy + radius * math.sin(math.radians(end))
        isx = cx + inner * math.cos(math.radians(end))
        isy = cy + inner * math.sin(math.radians(end))
        iex = cx + inner * math.cos(math.radians(start))
        iey = cy + inner * math.sin(math.radians(start))

        path = (
            f"M {_r(sx)} {_r(sy)} A {_r(radius)} {_r(radius)} 0 {large} 1 {_r(ex)} {_r(ey)} "
            f"L {_r(isx)} {_r(isy)} A {_r(inner)} {_r(inner)} 0 {large} 0 {_r(iex)} {_r(iey)} Z"
        )
        parts.append(
            f'<path d="{path}" fill="{brand.asset_colors.get(row.asset_class, brand.palette["muted"])}"/>'
        )
        angle += sweep

    parts.append(_text(cx, cy - 2, total_label, 13, brand.palette["navy"], anchor="middle", weight="700"))
    parts.append(_text(cx, cy + 13, "Total portfolio", 8, brand.palette["muted"], anchor="middle"))
    parts.append("</svg>")
    return "".join(parts)


def drift_chart(rows: list[AllocationRow], brand: Brand, width: int = WIDTH_NARROW, row_height: int = 24) -> str:
    """Diverging bars: how far each sleeve sits from its target weight."""
    if not rows:
        return ""

    height = row_height * len(rows) + 24
    # Fixed columns: category labels, then the plot, then room for value labels
    # on either side of the axis. Without reserved gutters a wide negative bar
    # runs straight through its own label.
    label_col = 74.0
    value_gutter = 30.0
    plot_left = label_col + 5
    plot_right = width - 2
    centre = (plot_left + plot_right) / 2
    max_drift = max(max(abs(r.drift_pct) for r in rows), 2.0)
    scale = ((plot_right - plot_left) / 2 - value_gutter) / max_drift

    parts = [_svg_open(width, height, "Allocation drift from target weights, in percentage points", brand)]
    parts.append(
        f'<line x1="{_r(centre)}" y1="10" x2="{_r(centre)}" y2="{height - 16}" '
        f'stroke="{brand.palette["rule"]}" stroke-width="0.9"/>'
    )

    for i, row in enumerate(rows):
        y = 10 + i * row_height
        bar_w = abs(row.drift_pct) * scale
        x = centre if row.drift_pct >= 0 else centre - bar_w
        fill = brand.palette["navy_soft"] if row.drift_pct >= 0 else brand.palette["gold"]
        parts.append(
            _text(label_col, y + 11.5, ASSET_SHORT.get(row.asset_class, row.asset_class), 8, brand.palette["ink"], anchor="end")
        )
        parts.append(
            f'<rect x="{_r(x)}" y="{_r(y + 3.5)}" width="{_r(max(bar_w, 0.8))}" height="10" '
            f'rx="1" fill="{fill}"/>'
        )
        label_x = centre + bar_w + 4 if row.drift_pct >= 0 else centre - bar_w - 4
        anchor = "start" if row.drift_pct >= 0 else "end"
        parts.append(
            _text(label_x, y + 12, f"{row.drift_pct:+.1f} pp", 7.5, brand.palette["muted"], anchor=anchor)
        )

    parts.append(
        _text(centre, height - 4, "Underweight  |  Overweight", 7, brand.palette["muted"], anchor="middle")
    )
    parts.append("</svg>")
    return "".join(parts)


def quarterly_chart(quarters: list[QuarterReturn], brand: Brand, width: int = WIDTH_WIDE, height: int = 190) -> str:
    """Grouped columns: quarterly return against benchmark, five quarters."""
    if not quarters:
        return ""

    left, right, top, bottom = 34, 8, 20, 28
    plot_w = width - left - right
    plot_h = height - top - bottom

    values = [q.portfolio for q in quarters] + [q.benchmark for q in quarters]
    span = max(abs(min(values)), abs(max(values)), 1.0) * 1.35
    ticks = _nice_ticks(-span, span, 4)
    y_low, y_high = ticks[0], ticks[-1]

    def y_at(v: float) -> float:
        return top + plot_h * (1 - (v - y_low) / (y_high - y_low))

    group_w = plot_w / len(quarters)
    bar_w = min(group_w * 0.32, 26)
    zero_y = y_at(0)

    parts = [_svg_open(width, height, "Quarterly return versus benchmark, trailing five quarters", brand)]
    for tick in ticks:
        y = y_at(tick)
        parts.append(
            f'<line x1="{left}" y1="{_r(y)}" x2="{left + plot_w}" y2="{_r(y)}" '
            f'stroke="{brand.palette["grid"]}" stroke-width="0.7"/>'
        )
        parts.append(_text(left - 6, _r(y) + 3.2, pct(tick, 0), 8, brand.palette["muted"], anchor="end"))

    for i, quarter in enumerate(quarters):
        centre = left + group_w * (i + 0.5)
        for offset, value, fill in (
            (-bar_w * 0.55, quarter.portfolio, brand.palette["navy"]),
            (bar_w * 0.55, quarter.benchmark, brand.palette["gold_soft"]),
        ):
            y = y_at(value)
            bar_top = min(y, zero_y)
            bar_h = max(abs(y - zero_y), 0.8)
            parts.append(
                f'<rect x="{_r(centre + offset - bar_w / 2)}" y="{_r(bar_top)}" '
                f'width="{_r(bar_w)}" height="{_r(bar_h)}" fill="{fill}"/>'
            )
            label_y = bar_top - 4 if value >= 0 else bar_top + bar_h + 9
            parts.append(
                _text(centre + offset, label_y, f"{value:+.1f}", 7, brand.palette["muted"], anchor="middle")
            )
        parts.append(_text(centre, height - 10, quarter.label, 8.5, brand.palette["ink"], anchor="middle"))

    parts.append(
        f'<line x1="{left}" y1="{_r(zero_y)}" x2="{left + plot_w}" y2="{_r(zero_y)}" '
        f'stroke="{brand.palette["ink"]}" stroke-width="1"/>'
    )
    parts.append("</svg>")
    return "".join(parts)
