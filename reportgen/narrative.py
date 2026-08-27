"""Per-client summary prose.

The paragraph at the top of the summary page is assembled from the client's own
numbers, so 220 reports read as 220 different letters rather than one mail
merge. Deterministic and rule-based on purpose: an advisory firm cannot ship
client-facing performance commentary that a language model might reword between
runs, and every clause here is traceable to a computed figure.
"""

from __future__ import annotations

from .formatting import money, pct
from .metrics import ClientMetrics
from .models import Client


def _direction(value: float) -> str:
    if value > 0.05:
        return "gained"
    if value < -0.05:
        return "declined"
    return "was essentially unchanged"


def summary_paragraph(client: Client, metrics: ClientMetrics) -> str:
    period = metrics.period.pretty
    verb = _direction(metrics.period_return)
    sentences: list[str] = []

    if verb == "was essentially unchanged":
        sentences.append(
            f"Your portfolio was essentially unchanged in {period}, closing at "
            f"{money(metrics.ending_value)}."
        )
    else:
        sentences.append(
            f"Your portfolio {verb} {pct(abs(metrics.period_return))} in {period}, closing at "
            f"{money(metrics.ending_value)} against {money(metrics.beginning_value)} at the start "
            "of the quarter."
        )

    if abs(metrics.excess_return) < 0.15:
        sentences.append(
            f"That tracked your blended benchmark almost exactly, which returned "
            f"{pct(metrics.benchmark_period_return)}."
        )
    elif metrics.outperformed:
        sentences.append(
            f"That is {pct(abs(metrics.excess_return))} ahead of your blended benchmark, which "
            f"returned {pct(metrics.benchmark_period_return)}."
        )
    else:
        sentences.append(
            f"That is {pct(abs(metrics.excess_return))} behind your blended benchmark, which "
            f"returned {pct(metrics.benchmark_period_return)}."
        )

    if metrics.contributions and metrics.withdrawals:
        sentences.append(
            f"You contributed {money(metrics.contributions)} and withdrew "
            f"{money(abs(metrics.withdrawals))} during the quarter, leaving "
            f"{money(metrics.investment_gain)} attributable to investment performance."
        )
    elif metrics.contributions:
        sentences.append(
            f"Contributions of {money(metrics.contributions)} were added during the quarter; the "
            f"remaining {money(metrics.investment_gain)} of the change came from investment performance."
        )
    elif metrics.withdrawals:
        sentences.append(
            f"Withdrawals of {money(abs(metrics.withdrawals))} were taken during the quarter, with "
            f"{money(metrics.investment_gain)} attributable to investment performance."
        )
    else:
        sentences.append(
            "There were no contributions or withdrawals this quarter, so the full change in value "
            "reflects investment performance."
        )

    drift = metrics.largest_drift
    if drift is not None and abs(drift.drift_pct) >= 3.0:
        side = "above" if drift.drift_pct > 0 else "below"
        sentences.append(
            f"{drift.asset_class} now sits {abs(drift.drift_pct):.1f} percentage points {side} its "
            f"{pct(drift.target_pct, 0)} target, which {client.advisor.name.split(',')[0]} will review "
            "with you at your next meeting."
        )
    else:
        sentences.append(
            f"Your allocation remains within tolerance of the {client.risk_profile.lower()} target model."
        )

    return " ".join(sentences)
