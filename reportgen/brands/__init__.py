"""Brand system.

Everything that makes a report look like it came from a particular firm lives
in a `Brand`: the name, the mark, the palette, the typefaces, the disclosures.
Nothing else in the pipeline holds a colour or a firm name, so adding a second
firm means adding a module here — not editing the renderer, the charts, or the
template.

    reportgen run 2026-Q2                    # the default brand
    reportgen run 2026-Q2 --brand farhad     # same 220 reports, different firm

The `--brand` flag exists mostly to keep the claim honest. A theming layer that
has only ever rendered one theme is a theming layer nobody has tested.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Brand:
    """A complete visual and editorial identity for the report."""

    key: str
    name: str
    tagline: str
    report_title: str
    address_line: str
    phone: str
    web: str
    registration: str

    #: Inline SVG for the masthead mark, drawn on a 48x48 viewBox.
    mark: str

    #: Core colours. Every key here is referenced by the stylesheet.
    palette: dict[str, str]

    #: Fill per asset class, ordered so the largest sleeves get the strongest tone.
    asset_colors: dict[str, str]

    font_display: str
    font_body: str

    disclosures: list[str] = field(default_factory=list)

    def color(self, name: str) -> str:
        return self.palette[name]


# Short forms for narrow chart gutters, where the full label will not fit.
# Shared across brands: this is a layout constraint, not an identity choice.
ASSET_SHORT = {
    "US Equity": "US Equity",
    "International Equity": "Intl Equity",
    "Fixed Income": "Fixed Income",
    "Real Assets": "Real Assets",
    "Cash & Equivalents": "Cash",
}

# Disclosure text every brand carries, because the project is a demonstration.
SYNTHETIC_DATA_NOTICE = (
    "{name} is a fictional entity created for this demonstration project. All client names, "
    "holdings, fund identifiers, and performance figures shown are synthetic."
)


def _registry() -> dict[str, Brand]:
    from .farhad import FARHAD
    from .meridian import MERIDIAN

    return {brand.key: brand for brand in (MERIDIAN, FARHAD)}


DEFAULT_BRAND = "meridian"


def available() -> list[str]:
    return sorted(_registry())


def get_brand(key: str | None = None) -> Brand:
    brands = _registry()
    resolved = (key or DEFAULT_BRAND).lower()
    if resolved not in brands:
        raise ValueError(f"unknown brand {key!r}; available: {', '.join(sorted(brands))}")
    return brands[resolved]
