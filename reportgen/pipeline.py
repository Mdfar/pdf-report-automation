"""Batch orchestration.

Fetch, compute, render, print, validate, record — for every client in the book,
with a bounded number of reports in flight at once.

Two design points carry the run time:

* Chromium is launched once and its pages are pooled (`reportgen.pdf`).
* Fetch and render are overlapped, so the pipeline is not idle waiting on the
  API between reports.

Failure is per report, never per run. One client with unparseable data produces
one quarantined failure row in the manifest; the other 219 reports still ship.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from pathlib import Path

from .models import Client, ReportPeriod
from .pdf import PdfEngine
from .render import ReportRenderer, output_filename, report_id
from .sources import PortfolioSource
from .validate import ValidationResult, validate_pdf


@dataclass
class BatchConfig:
    period: str
    output_dir: Path = Path("output")
    brand: str | None = None  # None: the default brand
    concurrency: int = 4
    browsers: int | None = None  # None: one browser per two workers
    limit: int | None = None
    only: list[str] | None = None  # render just these client ids
    keep_html: bool = False
    max_attempts: int = 2


@dataclass
class ReportOutcome:
    client_id: str
    client_name: str = ""
    household: str = ""
    advisor: str = ""
    status: str = "pending"  # ok | invalid | error
    path: Path | None = None
    pages: int = 0
    size_bytes: int = 0
    attempts: int = 0
    fetch_ms: float = 0.0
    render_ms: float = 0.0
    pdf_ms: float = 0.0
    validate_ms: float = 0.0
    total_ms: float = 0.0
    failures: str = ""

    @property
    def succeeded(self) -> bool:
        return self.status == "ok"


@dataclass
class BatchResult:
    period: str
    outcomes: list[ReportOutcome] = field(default_factory=list)
    started_at: float = 0.0
    finished_at: float = 0.0
    concurrency: int = 1
    browsers: int = 1
    brand: str = "meridian"
    startup_seconds: float = 0.0

    @property
    def wall_seconds(self) -> float:
        return round(self.finished_at - self.started_at, 3)

    @property
    def steady_seconds(self) -> float:
        """Wall time minus browser startup — the rate a longer run converges to."""
        return round(max(self.wall_seconds - self.startup_seconds, 0.001), 3)

    @property
    def succeeded(self) -> list[ReportOutcome]:
        return [o for o in self.outcomes if o.succeeded]

    @property
    def failed(self) -> list[ReportOutcome]:
        return [o for o in self.outcomes if not o.succeeded]

    @property
    def reports_per_minute(self) -> float:
        if self.wall_seconds <= 0:
            return 0.0
        return round(len(self.outcomes) / self.wall_seconds * 60, 1)

    @property
    def steady_reports_per_minute(self) -> float:
        return round(len(self.outcomes) / self.steady_seconds * 60, 1)

    @property
    def mean_ms(self) -> float:
        if not self.outcomes:
            return 0.0
        return round(sum(o.total_ms for o in self.outcomes) / len(self.outcomes), 1)

    @property
    def total_pages(self) -> int:
        return sum(o.pages for o in self.outcomes)

    @property
    def total_bytes(self) -> int:
        return sum(o.size_bytes for o in self.outcomes)


async def _produce_one(
    client_id: str,
    period: ReportPeriod,
    source: PortfolioSource,
    renderer: ReportRenderer,
    engine: PdfEngine,
    config: BatchConfig,
) -> ReportOutcome:
    outcome = ReportOutcome(client_id=client_id)
    started = time.perf_counter()

    for attempt in range(1, config.max_attempts + 1):
        outcome.attempts = attempt
        try:
            mark = time.perf_counter()
            client: Client = await source.fetch_client(client_id, period.label)
            outcome.fetch_ms = round((time.perf_counter() - mark) * 1000, 1)
            outcome.client_name = client.full_name
            outcome.household = client.household
            outcome.advisor = client.advisor.name

            mark = time.perf_counter()
            html, metrics = renderer.render(client, period)
            outcome.render_ms = round((time.perf_counter() - mark) * 1000, 1)

            destination = config.output_dir / output_filename(client, period)
            identifier = report_id(client, period)

            if config.keep_html:
                html_path = destination.with_suffix(".html")
                html_path.parent.mkdir(parents=True, exist_ok=True)
                html_path.write_text(html, encoding="utf-8")

            mark = time.perf_counter()
            await engine.render(
                html,
                destination,
                brand=renderer.brand,
                household=client.household,
                period=period.pretty,
                report_id=identifier,
            )
            outcome.pdf_ms = round((time.perf_counter() - mark) * 1000, 1)

            mark = time.perf_counter()
            validation: ValidationResult = validate_pdf(destination, client, period, metrics, identifier)
            outcome.validate_ms = round((time.perf_counter() - mark) * 1000, 1)

            outcome.path = destination
            outcome.pages = validation.pages
            outcome.size_bytes = validation.size_bytes
            outcome.status = "ok" if validation.ok else "invalid"
            outcome.failures = validation.failure_summary
            break

        except Exception as exc:
            outcome.status = "error"
            outcome.failures = f"{type(exc).__name__}: {exc}"
            if attempt >= config.max_attempts:
                break
            await asyncio.sleep(0.3 * attempt)

    outcome.total_ms = round((time.perf_counter() - started) * 1000, 1)
    return outcome


async def run_batch(
    source: PortfolioSource,
    config: BatchConfig,
    *,
    on_progress=None,
) -> BatchResult:
    period = ReportPeriod.from_label(config.period)
    config.output_dir.mkdir(parents=True, exist_ok=True)

    client_ids = await source.list_client_ids(period.label)
    if config.only:
        wanted = set(config.only)
        client_ids = [cid for cid in client_ids if cid in wanted]
        missing = wanted - set(client_ids)
        if missing:
            raise KeyError(f"unknown client id(s): {sorted(missing)}")
    if config.limit:
        client_ids = client_ids[: config.limit]

    renderer = ReportRenderer(brand=config.brand)
    result = BatchResult(
        period=period.label, concurrency=config.concurrency, brand=renderer.brand.key
    )
    gate = asyncio.Semaphore(config.concurrency)

    result.started_at = time.perf_counter()
    engine = PdfEngine(concurrency=config.concurrency, browsers=config.browsers)
    await engine.__aenter__()
    result.startup_seconds = round(time.perf_counter() - result.started_at, 3)
    result.browsers = engine.browsers

    try:

        async def worker(client_id: str) -> ReportOutcome:
            async with gate:
                outcome = await _produce_one(client_id, period, source, renderer, engine, config)
            if on_progress:
                on_progress(outcome)
            return outcome

        tasks = [asyncio.create_task(worker(cid)) for cid in client_ids]
        result.outcomes = list(await asyncio.gather(*tasks))
    finally:
        await engine.__aexit__(None, None, None)

    result.finished_at = time.perf_counter()
    result.outcomes.sort(key=lambda o: o.client_id)
    return result
