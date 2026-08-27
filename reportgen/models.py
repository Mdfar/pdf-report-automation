"""Typed domain models for the reporting pipeline.

Every value that reaches a template passes through these models first, so a
malformed API payload fails loudly at parse time instead of silently rendering
an empty cell in a client-facing PDF.
"""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field

AssetClass = Literal[
    "US Equity",
    "International Equity",
    "Fixed Income",
    "Real Assets",
    "Cash & Equivalents",
]

AccountType = Literal[
    "Individual",
    "Joint Tenants",
    "Traditional IRA",
    "Roth IRA",
    "Revocable Trust",
    "401(k) Rollover",
]

RiskProfile = Literal["Conservative", "Moderate", "Balanced", "Growth", "Aggressive"]


class Frozen(BaseModel):
    # extra="ignore" is the right posture for a vendor payload: the custodian
    # can add fields to its API without breaking this pipeline, and computed
    # fields survive a serialize/parse round trip through the REST layer.
    model_config = ConfigDict(frozen=True, extra="ignore")


class Advisor(Frozen):
    id: str
    name: str
    title: str
    email: str
    phone: str
    office: str


class Address(Frozen):
    line1: str
    line2: str | None = None
    city: str
    state: str
    postal_code: str


class Holding(Frozen):
    ticker: str
    name: str
    asset_class: AssetClass
    sector: str
    shares: float
    price: float
    cost_basis: float
    income_ytd: float = 0.0

    @computed_field  # type: ignore[prop-decorator]
    @property
    def market_value(self) -> float:
        return round(self.shares * self.price, 2)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def unrealized_gain(self) -> float:
        return round(self.market_value - self.cost_basis, 2)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def unrealized_gain_pct(self) -> float:
        if self.cost_basis <= 0:
            return 0.0
        return round((self.market_value - self.cost_basis) / self.cost_basis * 100, 2)


class Account(Frozen):
    id: str
    type: AccountType
    nickname: str
    opened: date
    holdings: list[Holding]

    @computed_field  # type: ignore[prop-decorator]
    @property
    def market_value(self) -> float:
        return round(sum(h.market_value for h in self.holdings), 2)


class ValuationPoint(Frozen):
    """One month-end observation of portfolio value and the blended benchmark."""

    as_of: date
    portfolio_value: float
    benchmark_index: float


class CashFlow(Frozen):
    date: date
    description: str
    amount: float  # positive = contribution, negative = withdrawal


class TargetAllocation(Frozen):
    asset_class: AssetClass
    target_pct: float


class Client(Frozen):
    id: str
    salutation: str
    full_name: str
    household: str
    email: str
    address: Address
    advisor: Advisor
    risk_profile: RiskProfile
    inception_date: date
    accounts: list[Account]
    valuations: list[ValuationPoint]
    cash_flows: list[CashFlow]
    target_allocation: list[TargetAllocation]
    advisory_fee_period: float
    dividends_period: float

    @computed_field  # type: ignore[prop-decorator]
    @property
    def market_value(self) -> float:
        return round(sum(a.market_value for a in self.accounts), 2)


class ReportPeriod(Frozen):
    """A reporting quarter, e.g. 2026-Q2."""

    label: str = Field(pattern=r"^\d{4}-Q[1-4]$")
    start: date
    end: date

    @classmethod
    def from_label(cls, label: str) -> ReportPeriod:
        year_s, q_s = label.split("-Q")
        year, quarter = int(year_s), int(q_s)
        starts = {1: (1, 1), 2: (4, 1), 3: (7, 1), 4: (10, 1)}
        ends = {1: (3, 31), 2: (6, 30), 3: (9, 30), 4: (12, 31)}
        return cls(
            label=label,
            start=date(year, *starts[quarter]),
            end=date(year, *ends[quarter]),
        )

    @property
    def pretty(self) -> str:
        quarter = self.label.split("-Q")[1]
        return f"Q{quarter} {self.start.year}"
