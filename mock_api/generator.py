"""Deterministic synthetic portfolio data.

Stands in for the custodial / portfolio-accounting system a real engagement
would read from. Seeded, so every run of the pipeline produces identical inputs
and the benchmark numbers are reproducible.

No real client data and no real securities: the fund universe below is a
fictional fund family belonging to the fictional firm used in this project.
"""

from __future__ import annotations

import random
from datetime import date, timedelta
from functools import lru_cache

from faker import Faker

from reportgen.models import (
    Account,
    AccountType,
    Address,
    Advisor,
    CashFlow,
    Client,
    Holding,
    ReportPeriod,
    TargetAllocation,
    ValuationPoint,
)

SEED = 20260101
CLIENT_COUNT = 220

# (ticker, name, asset_class, sector, base_price, annual_drift, annual_vol)
UNIVERSE: list[tuple[str, str, str, str, float, float, float]] = [
    ("MCEIX", "Meridian Core US Equity Index", "US Equity", "Diversified", 214.50, 0.089, 0.152),
    ("MLVIX", "Meridian Large Cap Value", "US Equity", "Value", 96.20, 0.071, 0.138),
    ("MSGIX", "Meridian Small Cap Growth", "US Equity", "Small Cap", 58.75, 0.098, 0.221),
    ("MEQDX", "Meridian Dividend Equity", "US Equity", "Dividend", 71.40, 0.065, 0.121),
    ("MTECX", "Meridian Technology Sector", "US Equity", "Technology", 143.85, 0.124, 0.264),
    ("MINTX", "Meridian International Developed Index", "International Equity", "Diversified", 68.30, 0.058, 0.166),
    ("MEMKX", "Meridian Emerging Markets", "International Equity", "Emerging", 44.15, 0.061, 0.219),
    ("MEURX", "Meridian European Equity", "International Equity", "Europe", 52.90, 0.049, 0.174),
    ("MAGGX", "Meridian Aggregate Bond Index", "Fixed Income", "Core Bond", 101.25, 0.034, 0.051),
    ("MSTBX", "Meridian Short Duration Treasury", "Fixed Income", "Treasury", 99.80, 0.029, 0.019),
    ("MMUNX", "Meridian Municipal Bond", "Fixed Income", "Municipal", 103.60, 0.031, 0.044),
    ("MCRDX", "Meridian Corporate Credit", "Fixed Income", "Corporate", 97.45, 0.041, 0.072),
    ("MTIPX", "Meridian Inflation-Protected Securities", "Fixed Income", "TIPS", 106.10, 0.033, 0.058),
    ("MREIX", "Meridian Real Estate Index", "Real Assets", "REITs", 88.65, 0.055, 0.187),
    ("MCOMX", "Meridian Commodities Strategy", "Real Assets", "Commodities", 34.20, 0.042, 0.203),
    ("MINFX", "Meridian Global Infrastructure", "Real Assets", "Infrastructure", 61.75, 0.051, 0.142),
    ("MGCSX", "Meridian Government Money Market", "Cash & Equivalents", "Money Market", 1.00, 0.045, 0.001),
]

MODEL_ALLOCATIONS: dict[str, dict[str, float]] = {
    "Conservative": {"US Equity": 20, "International Equity": 8, "Fixed Income": 60, "Real Assets": 5, "Cash & Equivalents": 7},
    "Moderate": {"US Equity": 32, "International Equity": 13, "Fixed Income": 45, "Real Assets": 6, "Cash & Equivalents": 4},
    "Balanced": {"US Equity": 40, "International Equity": 18, "Fixed Income": 33, "Real Assets": 6, "Cash & Equivalents": 3},
    "Growth": {"US Equity": 52, "International Equity": 22, "Fixed Income": 18, "Real Assets": 6, "Cash & Equivalents": 2},
    "Aggressive": {"US Equity": 62, "International Equity": 25, "Fixed Income": 7, "Real Assets": 5, "Cash & Equivalents": 1},
}

ADVISORS = [
    ("ADV-101", "Katherine Ross, CFP®", "Senior Wealth Advisor", "Boston"),
    ("ADV-102", "Daniel Whitfield, CFA", "Portfolio Manager", "Boston"),
    ("ADV-103", "Priya Raghunathan, CFP®", "Wealth Advisor", "Chicago"),
    ("ADV-104", "Marcus Delaney", "Senior Wealth Advisor", "Chicago"),
    ("ADV-105", "Elena Vasquez, CFA", "Director, Private Client", "San Francisco"),
    ("ADV-106", "Thomas Okonkwo, CFP®", "Wealth Advisor", "San Francisco"),
]

ACCOUNT_TYPES: list[AccountType] = [
    "Individual",
    "Joint Tenants",
    "Traditional IRA",
    "Roth IRA",
    "Revocable Trust",
    "401(k) Rollover",
]


def _month_ends(end: date, count: int) -> list[date]:
    """The `count` month-end dates ending at `end`, oldest first."""
    out: list[date] = []
    cursor = end
    for _ in range(count):
        out.append(cursor)
        cursor = cursor.replace(day=1) - timedelta(days=1)
    return list(reversed(out))


def _advisor(rng: random.Random) -> Advisor:
    adv_id, name, title, office = rng.choice(ADVISORS)
    slug = name.split(",")[0].lower().replace(" ", ".").replace("®", "")
    return Advisor(
        id=adv_id,
        name=name,
        title=title,
        email=f"{slug}@meridianwealth.example",
        phone=f"(617) 555-0{rng.randint(100, 199)}",
        office=office,
    )


def _correlated_walks(
    rng: random.Random,
    months: int,
    drift: float,
    vol: float,
    rho: float = 0.93,
) -> tuple[list[float], list[float]]:
    """Portfolio and blended-benchmark index paths, both starting at 100.

    The two are correlated (rho): a real portfolio tracks its blended benchmark
    closely and differs by manager skill and drift, not by wandering off on an
    independent random walk.
    """
    portfolio, benchmark = [100.0], [100.0]
    p_drift, p_vol = drift / 12, vol / (12 ** 0.5)
    b_drift = (drift * rng.uniform(0.90, 1.02)) / 12
    b_vol = (vol * rng.uniform(0.94, 1.04)) / (12 ** 0.5)
    residual = (1 - rho**2) ** 0.5
    for _ in range(months - 1):
        z_p = rng.gauss(0.0, 1.0)
        z_b = rho * z_p + residual * rng.gauss(0.0, 1.0)
        portfolio.append(max(portfolio[-1] * (1 + p_drift + p_vol * z_p), 0.01))
        benchmark.append(max(benchmark[-1] * (1 + b_drift + b_vol * z_b), 0.01))
    return portfolio, benchmark


# Cost-basis multipliers by asset class: how much of today's value was paid.
# Cash never has an embedded gain; equities carry the largest ones.
COST_BASIS_RANGE: dict[str, tuple[float, float]] = {
    "US Equity": (0.58, 1.08),
    "International Equity": (0.66, 1.11),
    "Fixed Income": (0.93, 1.06),
    "Real Assets": (0.72, 1.12),
    "Cash & Equivalents": (1.0, 1.0),
}


def _build_client(index: int, period: ReportPeriod, fake: Faker, rng: random.Random) -> Client:
    profile = rng.choices(
        ["Conservative", "Moderate", "Balanced", "Growth", "Aggressive"],
        weights=[12, 22, 31, 24, 11],
    )[0]
    model = MODEL_ALLOCATIONS[profile]

    first, last = fake.first_name(), fake.last_name()
    household_value = rng.choice(
        [
            rng.uniform(285_000, 900_000),
            rng.uniform(900_000, 3_400_000),
            rng.uniform(3_400_000, 12_500_000),
        ]
    )

    n_accounts = rng.choices([1, 2, 3, 4], weights=[26, 38, 24, 12])[0]
    types = rng.sample(ACCOUNT_TYPES, n_accounts)
    splits = [rng.uniform(0.6, 1.6) for _ in range(n_accounts)]
    total_split = sum(splits)

    accounts: list[Account] = []
    for i, (acct_type, split) in enumerate(zip(types, splits, strict=True)):
        acct_value = household_value * (split / total_split)
        holdings: list[Holding] = []
        for asset_class, target_pct in model.items():
            sleeve_value = acct_value * (target_pct / 100) * rng.uniform(0.82, 1.18)
            if sleeve_value < 1_000:
                continue
            candidates = [u for u in UNIVERSE if u[2] == asset_class]
            picks = rng.sample(candidates, min(len(candidates), rng.choice([1, 1, 2])))
            for ticker, name, a_class, sector, price, _, _ in picks:
                slice_value = sleeve_value / len(picks)
                live_price = round(price * rng.uniform(0.88, 1.19), 2)
                shares = round(slice_value / live_price, 3)
                if shares <= 0:
                    continue
                holdings.append(
                    Holding(
                        ticker=ticker,
                        name=name,
                        asset_class=a_class,  # type: ignore[arg-type]
                        sector=sector,
                        shares=shares,
                        price=live_price,
                        cost_basis=round(shares * live_price * rng.uniform(*COST_BASIS_RANGE[a_class]), 2),
                        income_ytd=round(shares * live_price * rng.uniform(0.002, 0.021), 2),
                    )
                )
        accounts.append(
            Account(
                id=f"MWP-{index:04d}-{i + 1}",
                type=acct_type,
                nickname=f"{last} {acct_type}",
                opened=fake.date_between(start_date=date(2009, 1, 1), end_date=date(2023, 6, 1)),
                holdings=holdings,
            )
        )

    ending_value = round(sum(a.market_value for a in accounts), 2)

    months = 25
    dates = _month_ends(period.end, months)
    equity_weight = (model["US Equity"] + model["International Equity"] + model["Real Assets"]) / 100
    drift = 0.028 + equity_weight * 0.062
    vol = 0.021 + equity_weight * 0.135
    path, bench_path = _correlated_walks(rng, months, drift, vol)
    scale = ending_value / path[-1]

    valuations = [
        ValuationPoint(as_of=d, portfolio_value=round(v * scale, 2), benchmark_index=round(b, 4))
        for d, v, b in zip(dates, path, bench_path, strict=True)
    ]

    cash_flows: list[CashFlow] = []
    for _ in range(rng.choices([0, 1, 2, 3], weights=[34, 33, 22, 11])[0]):
        when = fake.date_between(start_date=period.start, end_date=period.end)
        if rng.random() < 0.62:
            amount = round(rng.uniform(2_500, ending_value * 0.06), 2)
            desc = rng.choice(
                ["Contribution — ACH transfer", "Contribution — wire", "Annual IRA contribution"]
            )
        else:
            amount = -round(rng.uniform(2_000, ending_value * 0.045), 2)
            desc = rng.choice(
                ["Distribution — ACH transfer", "Required minimum distribution", "Withdrawal — check"]
            )
        cash_flows.append(CashFlow(date=when, description=desc, amount=amount))
    cash_flows.sort(key=lambda c: c.date)

    return Client(
        id=f"CLI-{index:04d}",
        salutation=rng.choice(["Mr.", "Ms.", "Dr.", "Mx."]),
        full_name=f"{first} {last}",
        household=f"The {last} Household",
        email=f"{first.lower()}.{last.lower()}@example.com",
        address=Address(
            line1=fake.street_address(),
            city=fake.city(),
            state=fake.state_abbr(),
            postal_code=fake.postcode(),
        ),
        advisor=_advisor(rng),
        risk_profile=profile,  # type: ignore[arg-type]
        inception_date=fake.date_between(start_date=date(2008, 1, 1), end_date=date(2022, 1, 1)),
        accounts=accounts,
        valuations=valuations,
        cash_flows=cash_flows,
        target_allocation=[
            TargetAllocation(asset_class=k, target_pct=v)  # type: ignore[arg-type]
            for k, v in model.items()
        ],
        advisory_fee_period=round(ending_value * rng.uniform(0.0018, 0.0031), 2),
        dividends_period=round(ending_value * rng.uniform(0.0021, 0.0064), 2),
    )


@lru_cache(maxsize=8)
def build_clients(period_label: str, count: int = CLIENT_COUNT) -> tuple[Client, ...]:
    """Build the full deterministic client book for a reporting period."""
    period = ReportPeriod.from_label(period_label)
    fake = Faker("en_US")
    Faker.seed(SEED)
    rng = random.Random(SEED)
    return tuple(_build_client(i + 1, period, fake, rng) for i in range(count))
