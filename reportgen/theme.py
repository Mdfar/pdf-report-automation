"""Firm identity and print palette.

Everything brand-specific lives here: swap this one module (plus the logo mark)
and the same pipeline produces another firm's house style.

Meridian Wealth Partners is fictional. It follows the visual conventions of
institutional client reporting — deep navy, a single muted gold accent, serif
display type, tabular figures — without imitating any real firm.
"""

from __future__ import annotations

FIRM = {
    "name": "Meridian Wealth Partners",
    "mark": "MWP",
    "tagline": "Private Client Advisory",
    "address_line": "One Post Office Square, Suite 3400 · Boston, MA 02109",
    "phone": "(617) 555-0100",
    "web": "meridianwealth.example",
    "crd": "CRD #000000",
    "report_title": "Quarterly Portfolio Review",
}

DISCLOSURES = [
    "This report is prepared for informational purposes and is not a substitute for the official "
    "account statements issued by your custodian. Where figures differ, the custodial statement governs.",
    "Performance is reported net of advisory fees and calculated using the Modified Dietz method, which "
    "weights contributions and withdrawals by the portion of the period they were invested.",
    "The blended benchmark is weighted to your stated target allocation and rebalanced quarterly. Index "
    "returns assume reinvestment of income and do not reflect advisory fees, transaction costs, or taxes.",
    "Past performance is not indicative of future results. All investing involves risk, including the "
    "possible loss of principal. Asset allocation does not assure a profit or protect against loss.",
    "Meridian Wealth Partners is a fictional entity created for this demonstration project. All client "
    "names, holdings, fund identifiers, and performance figures shown are synthetic.",
]

PALETTE = {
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
}

# Asset-class fills, ordered so the largest sleeves get the strongest tones.
ASSET_COLORS = {
    "US Equity": "#0A2540",
    "International Equity": "#2F5D8C",
    "Fixed Income": "#B0894B",
    "Real Assets": "#7C8B99",
    "Cash & Equivalents": "#C9D2DA",
}

# Short forms for narrow chart gutters, where the full label will not fit.
ASSET_SHORT = {
    "US Equity": "US Equity",
    "International Equity": "Intl Equity",
    "Fixed Income": "Fixed Income",
    "Real Assets": "Real Assets",
    "Cash & Equivalents": "Cash",
}

FONT_SERIF = "Georgia, 'Times New Roman', 'Liberation Serif', serif"
FONT_SANS = "'Helvetica Neue', Helvetica, Arial, 'Liberation Sans', sans-serif"
