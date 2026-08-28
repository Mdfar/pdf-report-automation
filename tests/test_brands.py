"""Brand system tests.

The point of a second brand is to keep the first one honest. These tests assert
that nothing outside `reportgen/brands/` decides what a report looks like — and
that the swap actually reaches the rendered page.
"""

from __future__ import annotations

import re

import pytest

from mock_api.generator import build_clients
from reportgen.brands import ASSET_SHORT, available, get_brand
from reportgen.models import ReportPeriod
from reportgen.render import ReportRenderer

PERIOD = ReportPeriod.from_label("2026-Q2")

# Every key the stylesheet reads. A brand missing one renders a broken page.
REQUIRED_PALETTE_KEYS = {
    "navy", "navy_soft", "gold", "gold_soft", "ink", "muted",
    "rule", "grid", "wash", "paper", "positive", "negative",
}


@pytest.fixture(scope="module")
def client():
    return build_clients("2026-Q2", 2)[0]


def test_at_least_two_brands_exist():
    """One brand is a hard-coded theme; two is a theming layer."""
    assert len(available()) >= 2
    assert "meridian" in available()


@pytest.mark.parametrize("key", available())
def test_brand_is_complete(key):
    brand = get_brand(key)
    assert REQUIRED_PALETTE_KEYS <= set(brand.palette), f"{key} is missing palette keys"
    assert set(ASSET_SHORT) <= set(brand.asset_colors), f"{key} is missing an asset class colour"
    assert brand.name and brand.tagline and brand.report_title
    assert brand.disclosures, f"{key} ships no disclosures"


@pytest.mark.parametrize("key", available())
def test_brand_colours_are_hex(key):
    brand = get_brand(key)
    for name, value in {**brand.palette, **brand.asset_colors}.items():
        assert re.fullmatch(r"#[0-9A-Fa-f]{6}", value), f"{key}.{name} = {value!r}"


@pytest.mark.parametrize("key", available())
def test_brand_mark_is_a_single_svg(key):
    mark = get_brand(key).mark.strip()
    assert mark.startswith("<svg") and mark.endswith("</svg>")
    assert mark.count("<svg") == 1
    assert 'viewBox="0 0 48 48"' in mark


def test_unknown_brand_is_rejected_with_the_options_listed():
    with pytest.raises(ValueError, match="meridian"):
        get_brand("not-a-brand")


@pytest.mark.parametrize("key", available())
def test_font_stacks_survive_autoescaping(key, client):
    """Regression guard.

    Autoescaping turned the quotes in "'Helvetica Neue', Helvetica, ..." into
    &#39;, which is an invalid font-family declaration — so every report
    silently fell back to the browser's default serif and none of the brand
    typography rendered at all. It looked fine, which is why it survived.
    """
    brand = get_brand(key)
    html, _ = ReportRenderer(brand=key).render(client, PERIOD)
    assert "&#39;" not in html
    assert f"font-family: {brand.font_body}" in html
    assert f"font-family: {brand.font_display}" in html


@pytest.mark.parametrize("key", available())
def test_brand_identity_reaches_the_page(key, client):
    brand = get_brand(key)
    html, _ = ReportRenderer(brand=key).render(client, PERIOD)
    assert brand.name in html
    assert brand.tagline in html
    assert brand.registration in html
    assert brand.palette["navy"] in html
    assert brand.mark.strip()[:40] in html  # the drawn mark, not a lettered box


def test_brands_produce_visibly_different_documents(client):
    """The swap has to change the artefact, not just a config value."""
    meridian, _ = ReportRenderer(brand="meridian").render(client, PERIOD)
    farhad, _ = ReportRenderer(brand="farhad").render(client, PERIOD)

    assert meridian != farhad
    assert get_brand("meridian").palette["gold"] not in farhad
    assert get_brand("farhad").palette["gold"] not in meridian
    assert "Meridian Wealth Partners" not in farhad


def test_the_same_numbers_survive_a_rebrand(client):
    """Rebranding must change presentation only — never a reported figure."""
    renderer = ReportRenderer(brand="meridian")
    _, meridian_metrics = renderer.render(client, PERIOD)
    _, farhad_metrics = ReportRenderer(brand="farhad").render(client, PERIOD)

    assert meridian_metrics.ending_value == farhad_metrics.ending_value
    assert meridian_metrics.period_return == farhad_metrics.period_return
    assert [h.ticker for h in meridian_metrics.holdings] == [
        h.ticker for h in farhad_metrics.holdings
    ]
