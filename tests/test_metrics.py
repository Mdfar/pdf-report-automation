"""Analytics tests.

The numbers on a client statement are the part nobody can eyeball at 220
reports a quarter, so they get the arithmetic tests.
"""

from __future__ import annotations

from datetime import date

import pytest

from mock_api.generator import build_clients
from reportgen.metrics import _modified_dietz, compute
from reportgen.models import ReportPeriod

PERIOD = ReportPeriod.from_label("2026-Q2")


def test_period_bounds():
    assert PERIOD.start == date(2026, 4, 1)
    assert PERIOD.end == date(2026, 6, 30)
    assert PERIOD.pretty == "Q2 2026"


def test_modified_dietz_without_flows_is_a_simple_return():
    assert _modified_dietz(100_000, 110_000, [], PERIOD.start, PERIOD.end) == pytest.approx(10.0)


def test_modified_dietz_excludes_contributions_from_performance():
    """A contribution that grows not at all must not read as a gain."""
    flows = [(date(2026, 4, 1), 50_000.0)]
    result = _modified_dietz(100_000, 150_000, flows, PERIOD.start, PERIOD.end)
    assert result == pytest.approx(0.0, abs=0.01)


def test_modified_dietz_weights_a_late_contribution_lightly():
    """Money that arrived on the last day barely had a chance to earn."""
    early = _modified_dietz(100_000, 160_000, [(date(2026, 4, 2), 50_000.0)], PERIOD.start, PERIOD.end)
    late = _modified_dietz(100_000, 160_000, [(date(2026, 6, 29), 50_000.0)], PERIOD.start, PERIOD.end)
    assert late > early


def test_modified_dietz_handles_a_withdrawal():
    result = _modified_dietz(100_000, 60_000, [(date(2026, 4, 1), -40_000.0)], PERIOD.start, PERIOD.end)
    assert result == pytest.approx(0.0, abs=0.01)


def test_metrics_reconcile_to_the_ending_value():
    """beginning + flows + gain must equal ending, for every client."""
    for client in build_clients("2026-Q2", 25):
        metrics = compute(client, PERIOD)
        reconstructed = (
            metrics.beginning_value
            + metrics.contributions
            + metrics.withdrawals
            + metrics.investment_gain
        )
        assert reconstructed == pytest.approx(metrics.ending_value, abs=0.02), client.id


def test_allocation_sums_to_one_hundred_percent():
    for client in build_clients("2026-Q2", 25):
        metrics = compute(client, PERIOD)
        assert sum(row.actual_pct for row in metrics.allocation) == pytest.approx(100.0, abs=0.05)
        assert sum(row.target_pct for row in metrics.allocation) == pytest.approx(100.0, abs=0.05)


def test_holdings_market_value_matches_portfolio_total():
    for client in build_clients("2026-Q2", 25):
        metrics = compute(client, PERIOD)
        total = sum(holding.market_value for holding in metrics.holdings)
        assert total == pytest.approx(client.market_value, abs=0.05), client.id


def test_holdings_are_deduplicated_across_accounts():
    """The same fund held in two accounts appears once, with shares combined."""
    for client in build_clients("2026-Q2", 40):
        metrics = compute(client, PERIOD)
        tickers = [holding.ticker for holding in metrics.holdings]
        assert len(tickers) == len(set(tickers)), client.id


def test_quarterly_history_covers_five_quarters_ending_this_period():
    metrics = compute(build_clients("2026-Q2", 1)[0], PERIOD)
    assert [q.label for q in metrics.quarters] == [
        "Q2 2025",
        "Q3 2025",
        "Q4 2025",
        "Q1 2026",
        "Q2 2026",
    ]


def test_growth_series_is_rebased_to_a_common_start():
    """Both lines must start at the same dollar value or the chart lies."""
    metrics = compute(build_clients("2026-Q2", 1)[0], PERIOD)
    assert len(metrics.growth) == 13
    assert metrics.growth[0].portfolio == pytest.approx(metrics.growth[0].benchmark, rel=1e-6)


def test_excess_return_is_portfolio_minus_benchmark():
    metrics = compute(build_clients("2026-Q2", 1)[0], PERIOD)
    assert metrics.excess_return == pytest.approx(
        metrics.period_return - metrics.benchmark_period_return, abs=0.01
    )


def test_generator_is_deterministic():
    first = build_clients("2026-Q2", 10)
    second = build_clients("2026-Q2", 10)
    assert [c.model_dump(mode="json") for c in first] == [c.model_dump(mode="json") for c in second]
