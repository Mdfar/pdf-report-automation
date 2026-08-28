"""Template, formatting, and chart tests.

These run without a browser: the HTML layer is testable on its own, which keeps
the fast feedback loop fast and leaves only genuine print behaviour to the
(slower) PDF tests.
"""

from __future__ import annotations

import re

import pytest
from jinja2 import UndefinedError

from mock_api.generator import build_clients
from reportgen import charts
from reportgen.brands import get_brand
from reportgen.formatting import money, money_signed, pct_signed, sign_class
from reportgen.metrics import compute
from reportgen.models import ReportPeriod
from reportgen.narrative import summary_paragraph
from reportgen.render import ReportRenderer, output_filename, report_id

PERIOD = ReportPeriod.from_label("2026-Q2")


@pytest.fixture(scope="module")
def renderer() -> ReportRenderer:
    return ReportRenderer()


@pytest.fixture(scope="module")
def brand():
    return get_brand()


@pytest.fixture(scope="module")
def clients():
    return build_clients("2026-Q2", 12)


def test_money_uses_accounting_parentheses_for_negatives():
    assert money(1234.5) == "$1,234.50"
    assert money(-1234.5) == "($1,234.50)"
    assert money(None) == "—"


def test_signed_helpers():
    assert money_signed(-10) == "-$10.00"
    assert money_signed(10) == "+$10.00"
    assert pct_signed(3.456) == "+3.46%"
    assert sign_class(-0.4) == "neg"
    assert sign_class(0) == "flat"


def test_report_id_is_stable_and_period_scoped(clients):
    client = clients[0]
    assert report_id(client, PERIOD) == report_id(client, PERIOD)
    assert report_id(client, PERIOD) != report_id(client, ReportPeriod.from_label("2026-Q1"))


def test_output_filename_is_filesystem_safe(clients):
    name = output_filename(clients[0], PERIOD)
    assert name.endswith(".pdf")
    assert not re.search(r"[\\/:*?\"<>|\s]", name)


def test_render_produces_no_template_debris(renderer, clients):
    for client in clients:
        html, _ = renderer.render(client, PERIOD)
        assert "{{" not in html and "{%" not in html
        assert "Undefined" not in html
        assert re.search(r"\bnan\b", html) is None


def test_render_includes_the_identifying_facts(renderer, clients):
    for client in clients:
        html, metrics = renderer.render(client, PERIOD)
        assert client.full_name in html
        assert client.household in html
        assert client.advisor.name in html
        assert f"${metrics.ending_value:,.2f}" in html
        assert report_id(client, PERIOD) in html


def test_every_holding_reaches_the_holdings_table(renderer, clients):
    for client in clients:
        html, metrics = renderer.render(client, PERIOD)
        for holding in metrics.holdings:
            assert holding.ticker in html, f"{client.id} missing {holding.ticker}"


def test_missing_context_variable_raises_rather_than_rendering_blank(renderer, clients):
    """StrictUndefined is the guard that stops a silent empty cell."""
    client = clients[0]
    metrics = compute(client, PERIOD)
    context = renderer.build_context(client, PERIOD, metrics)
    context.pop("firm")
    with pytest.raises(UndefinedError):
        renderer.template.render(**context)


def test_narrative_is_deterministic_and_mentions_the_period(clients):
    client = clients[0]
    metrics = compute(client, PERIOD)
    first = summary_paragraph(client, metrics)
    assert first == summary_paragraph(client, metrics)
    assert "Q2 2026" in first
    assert first.endswith(".")


def test_narrative_reports_direction_honestly(clients):
    for client in clients:
        metrics = compute(client, PERIOD)
        text = summary_paragraph(client, metrics)
        if metrics.period_return > 0.05:
            assert "gained" in text
        elif metrics.period_return < -0.05:
            assert "declined" in text


def test_charts_are_well_formed_svg(clients, brand):
    metrics = compute(clients[0], PERIOD)
    svgs = [
        charts.growth_chart(metrics.growth, brand),
        charts.donut_chart(metrics.allocation, "$1,000,000", brand),
        charts.drift_chart(metrics.allocation, brand),
        charts.quarterly_chart(metrics.quarters, brand),
    ]
    for svg in svgs:
        assert svg.startswith("<svg") and svg.endswith("</svg>")
        assert svg.count("<svg") == 1
        assert 'role="img"' in svg and "<title>" in svg  # accessible in the PDF text layer


def test_charts_are_deterministic(clients, brand):
    metrics = compute(clients[0], PERIOD)
    assert charts.growth_chart(metrics.growth, brand) == charts.growth_chart(metrics.growth, brand)


def test_chart_viewbox_matches_the_column_it_renders_in(clients, brand):
    """Guards the sizing contract documented in charts.py."""
    metrics = compute(clients[0], PERIOD)
    assert f'viewBox="0 0 {charts.WIDTH_FULL}' in charts.growth_chart(metrics.growth, brand)
    assert f'viewBox="0 0 {charts.WIDTH_WIDE}' in charts.quarterly_chart(metrics.quarters, brand)
    assert f'viewBox="0 0 {charts.WIDTH_NARROW}' in charts.drift_chart(metrics.allocation, brand)


def test_empty_inputs_do_not_crash_chart_generation(brand):
    assert charts.growth_chart([], brand) == ""
    assert charts.donut_chart([], "$0", brand) == ""
    assert charts.drift_chart([], brand) == ""
    assert charts.quarterly_chart([], brand) == ""


def test_nice_ticks_are_round_numbers_that_span_the_data():
    ticks = charts._nice_ticks(1013.0, 98_450.0)
    assert ticks[0] <= 1013.0 and ticks[-1] >= 98_450.0
    assert len(ticks) >= 3
