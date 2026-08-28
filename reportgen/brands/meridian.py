"""Meridian Wealth Partners — the default brand.

A fictional private-client advisory firm, dressed in the conventions
institutional client reporting actually uses: deep navy, a single muted gold
accent, serif display type, and tabular figures throughout. Fictional on
purpose — a demonstration report must never be mistakable for a real firm's
real statement.

The mark reads the name literally: a globe crossed by a meridian, with the
meridian line itself extended past the sphere in gold.
"""

from __future__ import annotations

from . import SYNTHETIC_DATA_NOTICE, Brand

NAME = "Meridian Wealth Partners"

MARK = """
<svg viewBox="0 0 48 48" width="100%" height="100%" aria-hidden="true"
     xmlns="http://www.w3.org/2000/svg">
  <circle cx="24" cy="24" r="14" fill="none" stroke="#FFFFFF" stroke-width="1.6" opacity="0.6"/>
  <ellipse cx="24" cy="24" rx="6.2" ry="14" fill="none" stroke="#FFFFFF" stroke-width="1.6" opacity="0.6"/>
  <line x1="24" y1="4" x2="24" y2="44" stroke="#B0894B" stroke-width="2.2"/>
</svg>
"""

MERIDIAN = Brand(
    key="meridian",
    name=NAME,
    tagline="Private Client Advisory",
    report_title="Quarterly Portfolio Review",
    address_line="One Post Office Square, Suite 3400 · Boston, MA 02109",
    phone="(617) 555-0100",
    web="meridianwealth.example",
    registration="CRD #000000",
    mark=MARK,
    palette={
        "navy": "#0A2540",
        "navy_soft": "#2F5D8C",
        "gold": "#B0894B",
        "gold_soft": "#D8C79E",
        "ink": "#12263F",
        "muted": "#6B7785",
        "rule": "#D6DCE3",
        "grid": "#E4E9EE",
        "wash": "#F6F8FA",
        "paper": "#FFFFFF",
        "positive": "#1B6B4A",
        "negative": "#A33A31",
    },
    asset_colors={
        "US Equity": "#0A2540",
        "International Equity": "#2F5D8C",
        "Fixed Income": "#B0894B",
        "Real Assets": "#7C8B99",
        "Cash & Equivalents": "#C9D2DA",
    },
    font_display="Georgia, 'Times New Roman', 'Liberation Serif', serif",
    font_body="'Helvetica Neue', Helvetica, Arial, 'Liberation Sans', sans-serif",
    disclosures=[
        "This report is prepared for informational purposes and is not a substitute for the official "
        "account statements issued by your custodian. Where figures differ, the custodial statement governs.",
        "Performance is reported net of advisory fees and calculated using the Modified Dietz method, which "
        "weights contributions and withdrawals by the portion of the period they were invested.",
        "The blended benchmark is weighted to your stated target allocation and rebalanced quarterly. Index "
        "returns assume reinvestment of income and do not reflect advisory fees, transaction costs, or taxes.",
        "Past performance is not indicative of future results. All investing involves risk, including the "
        "possible loss of principal. Asset allocation does not assure a profit or protect against loss.",
        SYNTHETIC_DATA_NOTICE.format(name=NAME),
    ],
)
