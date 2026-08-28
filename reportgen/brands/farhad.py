"""Farhad Mohammad — Automation Engineering.

The second brand exists to prove the first one is not hard-coded. It is
deliberately built on different structural choices, not just different hex
values: a sans display face instead of a serif, graphite instead of navy, and a
signal teal where Meridian uses gold. If the pipeline can render both without a
line changing outside this directory, the theming layer is real.

The mark is a geometric F whose middle arm runs forward into an arrowhead —
records moving through a pipeline.
"""

from __future__ import annotations

from . import SYNTHETIC_DATA_NOTICE, Brand

NAME = "Farhad Mohammad"

MARK = """
<svg viewBox="0 0 48 48" width="100%" height="100%" aria-hidden="true"
     xmlns="http://www.w3.org/2000/svg">
  <rect x="13" y="11" width="3.4" height="26" fill="#FFFFFF"/>
  <rect x="13" y="11" width="17" height="3.4" fill="#FFFFFF"/>
  <rect x="13" y="22.3" width="12.4" height="3.4" fill="#2FA88C"/>
  <path d="M26.6 19.6 L33.6 24 L26.6 28.4 Z" fill="#2FA88C"/>
</svg>
"""

FARHAD = Brand(
    key="farhad",
    name=NAME,
    tagline="Automation Engineering",
    report_title="Quarterly Portfolio Review",
    address_line="Automation and data engineering · Available worldwide",
    phone="github.com/Mdfar",
    web="github.com/Mdfar/pdf-report-automation",
    registration="Sample output · not a financial services firm",
    mark=MARK,
    palette={
        # Same keys as every brand; the stylesheet only ever reads these names.
        # "navy" is the primary structural colour, whatever hue a brand gives it.
        "navy": "#15191E",
        "navy_soft": "#3D474F",
        "gold": "#0E7C66",
        "gold_soft": "#9CCBBF",
        "ink": "#1B2127",
        "muted": "#6E7B85",
        "rule": "#D9DFE4",
        "grid": "#E8ECEF",
        "wash": "#F4F6F7",
        "paper": "#FFFFFF",
        "positive": "#0E7C66",
        "negative": "#B4551F",
    },
    asset_colors={
        "US Equity": "#15191E",
        "International Equity": "#0E7C66",
        "Fixed Income": "#4E606B",
        "Real Assets": "#9CCBBF",
        "Cash & Equivalents": "#CFD7DC",
    },
    font_display="'Helvetica Neue', Helvetica, Arial, 'Liberation Sans', sans-serif",
    font_body="'Helvetica Neue', Helvetica, Arial, 'Liberation Sans', sans-serif",
    disclosures=[
        "This document is a sample produced by an automated reporting pipeline to demonstrate "
        "batch generation, layout, and validation. It is not financial advice and not a client statement.",
        "Performance is calculated using the Modified Dietz method, which weights contributions and "
        "withdrawals by the portion of the period they were invested.",
        "The blended benchmark is weighted to the stated target allocation and rebalanced quarterly. "
        "Index returns assume reinvestment of income and do not reflect fees, transaction costs, or taxes.",
        SYNTHETIC_DATA_NOTICE.format(name="The advisory firm shown in this sample"),
        "Pipeline source: github.com/Mdfar/pdf-report-automation",
    ],
)
