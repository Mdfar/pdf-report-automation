"""HTML assembly.

One Jinja environment is built per process and reused for every client in the
batch — template compilation is the kind of per-report cost that turns a
20-minute run into a two-hour one.
"""

from __future__ import annotations

import hashlib
from datetime import date
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape
from markupsafe import Markup

from . import charts
from .formatting import FILTERS
from .metrics import ClientMetrics, compute
from .models import Client, ReportPeriod
from .narrative import summary_paragraph
from .theme import ASSET_COLORS, DISCLOSURES, FIRM, FONT_SANS, FONT_SERIF, PALETTE

TEMPLATE_DIR = Path(__file__).parent / "templates"


def report_id(client: Client, period: ReportPeriod) -> str:
    """Stable per-client, per-period identifier printed on the report."""
    digest = hashlib.sha1(f"{client.id}:{period.label}".encode()).hexdigest()[:8].upper()
    return f"{period.label}-{digest}"


def output_filename(client: Client, period: ReportPeriod) -> str:
    safe_name = client.full_name.replace(" ", "_").replace("/", "-")
    return f"{period.label}_{client.id}_{safe_name}.pdf"


class ReportRenderer:
    """Renders a `Client` into the finished report HTML."""

    def __init__(self, template_dir: Path | None = None, generated_on: date | None = None) -> None:
        self.env = Environment(
            loader=FileSystemLoader(template_dir or TEMPLATE_DIR),
            autoescape=select_autoescape(["html", "j2"]),
            undefined=StrictUndefined,  # a missing variable fails the build, never a blank cell
            trim_blocks=True,
            lstrip_blocks=True,
        )
        self.env.filters.update(FILTERS)
        self.template = self.env.get_template("report.html.j2")
        self.generated_on = generated_on or date.today()

    def build_context(self, client: Client, period: ReportPeriod, metrics: ClientMetrics) -> dict:
        return {
            "client": client,
            "period": period,
            "metrics": metrics,
            "narrative": summary_paragraph(client, metrics),
            "firm": FIRM,
            "disclosures": DISCLOSURES,
            "palette": PALETTE,
            "asset_colors": ASSET_COLORS,
            "font_sans": FONT_SANS,
            "font_serif": FONT_SERIF,
            "generated_on": self.generated_on,
            "report_id": report_id(client, period),
            "charts": {
                "growth": Markup(charts.growth_chart(metrics.growth)),
                "donut": Markup(
                    charts.donut_chart(
                        metrics.allocation,
                        total_label=FILTERS["money0"](metrics.ending_value),
                    )
                ),
                "drift": Markup(charts.drift_chart(metrics.allocation)),
                "quarterly": Markup(charts.quarterly_chart(metrics.quarters)),
            },
        }

    def render(self, client: Client, period: ReportPeriod) -> tuple[str, ClientMetrics]:
        metrics = compute(client, period)
        html = self.template.render(**self.build_context(client, period, metrics))
        return html, metrics
