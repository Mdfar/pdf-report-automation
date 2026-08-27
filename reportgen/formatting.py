"""Display formatting.

Registered as Jinja filters and reused by the chart module, so a number is
formatted exactly one way no matter where it appears in the report.
"""

from __future__ import annotations

from datetime import date

MONTHS_SHORT = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def money(value: float | None, decimals: int = 2) -> str:
    """1234567.891 -> '$1,234,567.89'; negatives in accounting parentheses."""
    if value is None:
        return "—"
    prefix = "(" if value < 0 else ""
    suffix = ")" if value < 0 else ""
    return f"{prefix}${abs(value):,.{decimals}f}{suffix}"


def money0(value: float | None) -> str:
    return money(value, decimals=0)


def money_signed(value: float | None) -> str:
    """Explicit +/- rather than parentheses, for gain/loss lines."""
    if value is None:
        return "—"
    sign = "-" if value < 0 else "+"
    return f"{sign}${abs(value):,.2f}"


def pct(value: float | None, decimals: int = 2) -> str:
    if value is None:
        return "—"
    return f"{value:,.{decimals}f}%"


def pct_signed(value: float | None, decimals: int = 2) -> str:
    if value is None:
        return "—"
    return f"{value:+,.{decimals}f}%"


def shares(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value:,.3f}"


def date_long(value: date | None) -> str:
    if value is None:
        return "—"
    return f"{MONTHS_SHORT[value.month - 1]} {value.day}, {value.year}"


def date_short(value: date | None) -> str:
    if value is None:
        return "—"
    return f"{value.month:02d}/{value.day:02d}/{value.year}"


def month_label(value: date) -> str:
    return f"{MONTHS_SHORT[value.month - 1]} '{str(value.year)[2:]}"


def sign_class(value: float | None) -> str:
    """CSS class name for positive / negative / flat values."""
    if value is None or abs(value) < 1e-9:
        return "flat"
    return "pos" if value > 0 else "neg"


FILTERS = {
    "money": money,
    "money0": money0,
    "money_signed": money_signed,
    "pct": pct,
    "pct_signed": pct_signed,
    "shares": shares,
    "date_long": date_long,
    "date_short": date_short,
    "month_label": month_label,
    "sign_class": sign_class,
}
