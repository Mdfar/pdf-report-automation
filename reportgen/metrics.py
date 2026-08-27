"""Performance analytics.

Turns a raw `Client` payload into the exact set of numbers the report shows.
All calendar/series work goes through pandas; returns use Modified Dietz so
that mid-period contributions and withdrawals do not distort performance.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import pandas as pd

from .models import Client, ReportPeriod

GROWTH_MONTHS = 13  # trailing 12 months plus the starting point
QUARTERS_SHOWN = 5


@dataclass(frozen=True)
class ReturnRow:
    label: str
    portfolio: float | None
    benchmark: float | None

    @property
    def delta(self) -> float | None:
        if self.portfolio is None or self.benchmark is None:
            return None
        return round(self.portfolio - self.benchmark, 2)


@dataclass(frozen=True)
class AllocationRow:
    asset_class: str
    market_value: float
    actual_pct: float
    target_pct: float

    @property
    def drift_pct(self) -> float:
        return round(self.actual_pct - self.target_pct, 2)


@dataclass(frozen=True)
class HoldingRow:
    ticker: str
    name: str
    asset_class: str
    shares: float
    price: float
    market_value: float
    cost_basis: float
    weight_pct: float

    @property
    def unrealized_gain(self) -> float:
        return round(self.market_value - self.cost_basis, 2)

    @property
    def unrealized_gain_pct(self) -> float:
        if self.cost_basis <= 0:
            return 0.0
        return round((self.market_value - self.cost_basis) / self.cost_basis * 100, 2)


@dataclass(frozen=True)
class SeriesPoint:
    label: str
    as_of: date
    portfolio: float
    benchmark: float


@dataclass(frozen=True)
class QuarterReturn:
    label: str
    portfolio: float
    benchmark: float


@dataclass(frozen=True)
class ClientMetrics:
    period: ReportPeriod
    beginning_value: float
    ending_value: float
    contributions: float
    withdrawals: float
    investment_gain: float
    period_return: float
    benchmark_period_return: float
    returns: list[ReturnRow]
    allocation: list[AllocationRow]
    holdings: list[HoldingRow]
    growth: list[SeriesPoint]
    quarters: list[QuarterReturn]
    top_holdings: list[HoldingRow]
    lagging_holdings: list[HoldingRow]
    dividends: float
    advisory_fee: float
    largest_drift: AllocationRow | None

    @property
    def net_flows(self) -> float:
        return round(self.contributions + self.withdrawals, 2)

    @property
    def excess_return(self) -> float:
        return round(self.period_return - self.benchmark_period_return, 2)

    @property
    def outperformed(self) -> bool:
        return self.excess_return > 0


def _valuation_frame(client: Client) -> pd.DataFrame:
    frame = pd.DataFrame(
        [
            {
                "as_of": pd.Timestamp(v.as_of),
                "portfolio": v.portfolio_value,
                "benchmark": v.benchmark_index,
            }
            for v in client.valuations
        ]
    )
    return frame.sort_values("as_of").set_index("as_of")


def _value_on_or_before(frame: pd.DataFrame, when: date, column: str) -> float | None:
    window = frame.loc[frame.index <= pd.Timestamp(when), column]
    return float(window.iloc[-1]) if len(window) else None


def _simple_return(frame: pd.DataFrame, start: date, end: date, column: str) -> float | None:
    begin = _value_on_or_before(frame, start, column)
    finish = _value_on_or_before(frame, end, column)
    if begin is None or finish is None or begin <= 0:
        return None
    return round((finish / begin - 1) * 100, 2)


def _modified_dietz(
    beginning: float,
    ending: float,
    flows: list[tuple[date, float]],
    start: date,
    end: date,
) -> float:
    """Return for a period that had external cash flows, in percent.

    Weights each flow by the fraction of the period it was actually invested,
    which is what keeps a large mid-quarter contribution from reading as
    performance.
    """
    total_days = (end - start).days or 1
    if beginning <= 0 and not flows:
        return 0.0

    flow_total = sum(amount for _, amount in flows)
    weighted = sum(
        amount * ((total_days - max((when - start).days, 0)) / total_days) for when, amount in flows
    )
    denominator = beginning + weighted
    if denominator <= 0:
        return 0.0
    return round((ending - beginning - flow_total) / denominator * 100, 2)


def _quarter_bounds(frame: pd.DataFrame, period: ReportPeriod) -> list[ReportPeriod]:
    label_year, label_q = period.label.split("-Q")
    year, quarter = int(label_year), int(label_q)
    out: list[ReportPeriod] = []
    for _ in range(QUARTERS_SHOWN):
        out.append(ReportPeriod.from_label(f"{year}-Q{quarter}"))
        quarter -= 1
        if quarter == 0:
            quarter, year = 4, year - 1
    return list(reversed(out))


def compute(client: Client, period: ReportPeriod) -> ClientMetrics:
    frame = _valuation_frame(client)

    beginning_value = _value_on_or_before(frame, period.start, "portfolio") or 0.0
    ending_value = _value_on_or_before(frame, period.end, "portfolio") or client.market_value

    in_period = [(cf.date, cf.amount) for cf in client.cash_flows if period.start <= cf.date <= period.end]
    contributions = round(sum(a for _, a in in_period if a > 0), 2)
    withdrawals = round(sum(a for _, a in in_period if a < 0), 2)
    investment_gain = round(ending_value - beginning_value - contributions - withdrawals, 2)

    period_return = _modified_dietz(beginning_value, ending_value, in_period, period.start, period.end)
    benchmark_period_return = _simple_return(frame, period.start, period.end, "benchmark") or 0.0

    year_start = date(period.end.year - 1, 12, 31)
    one_year_ago = date(period.end.year - 1, period.end.month, period.end.day)
    history_start = frame.index[0].date()
    years_of_history = max((period.end - history_start).days / 365.25, 0.01)

    def annualized(column: str) -> float | None:
        begin = _value_on_or_before(frame, history_start, column)
        finish = _value_on_or_before(frame, period.end, column)
        if not begin or not finish or begin <= 0:
            return None
        return round(((finish / begin) ** (1 / years_of_history) - 1) * 100, 2)

    returns = [
        ReturnRow(period.pretty, period_return, benchmark_period_return),
        ReturnRow(
            "Year to date",
            _simple_return(frame, year_start, period.end, "portfolio"),
            _simple_return(frame, year_start, period.end, "benchmark"),
        ),
        ReturnRow(
            "Trailing 1 year",
            _simple_return(frame, one_year_ago, period.end, "portfolio"),
            _simple_return(frame, one_year_ago, period.end, "benchmark"),
        ),
        ReturnRow(
            f"Trailing {years_of_history:.0f} years (annualized)",
            annualized("portfolio"),
            annualized("benchmark"),
        ),
    ]

    by_class: dict[str, float] = {}
    for account in client.accounts:
        for holding in account.holdings:
            by_class[holding.asset_class] = by_class.get(holding.asset_class, 0.0) + holding.market_value
    total_value = sum(by_class.values()) or 1.0
    targets = {t.asset_class: t.target_pct for t in client.target_allocation}
    allocation = [
        AllocationRow(
            asset_class=asset_class,
            market_value=round(value, 2),
            actual_pct=round(value / total_value * 100, 2),
            target_pct=targets.get(asset_class, 0.0),
        )
        for asset_class, value in sorted(by_class.items(), key=lambda kv: -kv[1])
    ]

    aggregated: dict[str, dict] = {}
    for account in client.accounts:
        for holding in account.holdings:
            row = aggregated.setdefault(
                holding.ticker,
                {
                    "name": holding.name,
                    "asset_class": holding.asset_class,
                    "shares": 0.0,
                    "price": holding.price,
                    "market_value": 0.0,
                    "cost_basis": 0.0,
                },
            )
            row["shares"] += holding.shares
            row["market_value"] += holding.market_value
            row["cost_basis"] += holding.cost_basis

    holdings = sorted(
        (
            HoldingRow(
                ticker=ticker,
                name=row["name"],
                asset_class=row["asset_class"],
                shares=round(row["shares"], 3),
                price=row["price"],
                market_value=round(row["market_value"], 2),
                cost_basis=round(row["cost_basis"], 2),
                weight_pct=round(row["market_value"] / total_value * 100, 2),
            )
            for ticker, row in aggregated.items()
        ),
        key=lambda h: -h.market_value,
    )

    tail = frame.tail(GROWTH_MONTHS)
    base_portfolio = float(tail["portfolio"].iloc[0])
    base_benchmark = float(tail["benchmark"].iloc[0])
    growth = [
        SeriesPoint(
            label=f"{stamp.strftime('%b')} '{stamp.strftime('%y')}",
            as_of=stamp.date(),
            portfolio=round(float(row["portfolio"]), 2),
            benchmark=round(float(row["benchmark"]) / base_benchmark * base_portfolio, 2),
        )
        for stamp, row in tail.iterrows()
    ]

    quarters: list[QuarterReturn] = []
    for quarter in _quarter_bounds(frame, period):
        portfolio_return = _simple_return(frame, quarter.start, quarter.end, "portfolio")
        benchmark_return = _simple_return(frame, quarter.start, quarter.end, "benchmark")
        if portfolio_return is None or benchmark_return is None:
            continue
        quarters.append(QuarterReturn(quarter.pretty, portfolio_return, benchmark_return))

    ranked = sorted(holdings, key=lambda h: -h.unrealized_gain_pct)
    largest_drift = max(allocation, key=lambda a: abs(a.drift_pct)) if allocation else None

    return ClientMetrics(
        period=period,
        beginning_value=round(beginning_value, 2),
        ending_value=round(ending_value, 2),
        contributions=contributions,
        withdrawals=withdrawals,
        investment_gain=investment_gain,
        period_return=period_return,
        benchmark_period_return=benchmark_period_return,
        returns=returns,
        allocation=allocation,
        holdings=holdings,
        growth=growth,
        quarters=quarters,
        top_holdings=ranked[:5],
        lagging_holdings=list(reversed(ranked[-3:])),
        dividends=client.dividends_period,
        advisory_fee=client.advisory_fee_period,
        largest_drift=largest_drift,
    )
