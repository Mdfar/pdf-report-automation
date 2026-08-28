"""Command line interface.

    reportgen run 2026-Q2 --concurrency 8
    reportgen run 2026-Q2 --source api --api-url http://localhost:8000
    reportgen preview 2026-Q2 --client CLI-0007 --keep-html
    reportgen verify output
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

import typer
from rich.console import Console
from rich.progress import (
    BarColumn,
    MofNCompleteColumn,
    Progress,
    SpinnerColumn,
    TextColumn,
    TimeElapsedColumn,
)
from rich.table import Table

from .brands import DEFAULT_BRAND, available, get_brand
from .manifest import write_manifest, write_summary
from .models import ReportPeriod
from .pipeline import BatchConfig, BatchResult, run_batch
from .sources import LocalSource, build_source

app = typer.Typer(add_completion=False, help="Batch PDF client reporting.")
console = Console()

DEFAULT_API_URL = os.getenv("PORTFOLIO_API_URL", "http://localhost:8000")
DEFAULT_API_KEY = os.getenv("PORTFOLIO_API_KEY", "demo-key")


def _report_table(result: BatchResult) -> Table:
    table = Table(box=None, pad_edge=False, show_edge=False)
    table.add_column("", style="dim")
    table.add_column("", justify="right")

    ok = len(result.succeeded)
    total = len(result.outcomes)
    table.add_row("Reports generated", f"{ok} of {total}")
    table.add_row("Pages written", f"{result.total_pages:,}")
    table.add_row("Output size", f"{result.total_bytes / 1_048_576:.1f} MB")
    table.add_row("Wall time", f"{result.wall_seconds:.1f}s")
    table.add_row("Throughput", f"{result.reports_per_minute:,.1f} reports/min")
    table.add_row("Mean per report", f"{result.mean_ms:,.0f} ms")
    table.add_row("Concurrency", str(result.concurrency))
    table.add_row("Brand", result.brand)
    return table


def _print_failures(result: BatchResult) -> None:
    if not result.failed:
        console.print("[green]All reports passed validation.[/green]")
        return
    console.print(f"\n[red]{len(result.failed)} report(s) failed validation:[/red]")
    failures = Table("Client", "Status", "Detail", box=None)
    for outcome in result.failed[:20]:
        failures.add_row(outcome.client_id, outcome.status, outcome.failures[:110])
    console.print(failures)


@app.command()
def run(
    period: str = typer.Argument(..., help="Reporting quarter, e.g. 2026-Q2"),
    source: str = typer.Option("local", "--source", help="local (in-process) or api (REST)"),
    concurrency: int = typer.Option(4, "--concurrency", "-c", min=1, max=32),
    limit: int | None = typer.Option(None, "--limit", "-n", help="Only the first N clients"),
    output: Path = typer.Option(Path("output"), "--out", "-o"),
    api_url: str = typer.Option(DEFAULT_API_URL, "--api-url"),
    api_key: str = typer.Option(DEFAULT_API_KEY, "--api-key"),
    brand: str = typer.Option(DEFAULT_BRAND, "--brand", help=f"Report identity: {', '.join(available())}"),
    keep_html: bool = typer.Option(False, "--keep-html", help="Write the intermediate HTML beside each PDF"),
) -> None:
    """Generate the full batch of client reports for a quarter."""
    ReportPeriod.from_label(period)  # fail fast on a bad period
    try:
        identity = get_brand(brand)
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc

    config = BatchConfig(
        period=period,
        output_dir=output,
        concurrency=concurrency,
        limit=limit,
        brand=brand,
        keep_html=keep_html,
    )
    backend = build_source(source, api_url=api_url, api_key=api_key)

    console.print(
        f"\n[bold]{identity.name}[/bold] · {identity.report_title} · [bold]{period}[/bold]"
        f"  [dim](source: {source}, concurrency: {concurrency}, brand: {identity.key})[/dim]\n"
    )

    async def _run() -> BatchResult:
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(bar_width=34),
            MofNCompleteColumn(),
            TimeElapsedColumn(),
            console=console,
        ) as progress:
            task = progress.add_task("Rendering reports", total=None)

            def advance(outcome) -> None:
                progress.update(
                    task,
                    advance=1,
                    description=f"Rendering reports [dim]{outcome.client_id}[/dim]",
                )

            ids = await backend.list_client_ids(period)
            progress.update(task, total=min(len(ids), limit) if limit else len(ids))
            try:
                return await run_batch(backend, config, on_progress=advance)
            finally:
                await backend.aclose()

    result = asyncio.run(_run())

    manifest_path = write_manifest(result, output / "manifest.csv")
    summary_path = write_summary(result, output / "run_summary.json")

    console.print()
    console.print(_report_table(result))
    _print_failures(result)
    console.print(f"\n[dim]{manifest_path}  ·  {summary_path}[/dim]")

    if result.failed:
        raise typer.Exit(code=1)


@app.command()
def preview(
    period: str = typer.Argument(..., help="Reporting quarter, e.g. 2026-Q2"),
    client: str = typer.Option("CLI-0001", "--client", help="Client id to render"),
    output: Path = typer.Option(Path("output"), "--out", "-o"),
    brand: str = typer.Option(DEFAULT_BRAND, "--brand", help=f"Report identity: {', '.join(available())}"),
    keep_html: bool = typer.Option(True, "--keep-html/--no-keep-html"),
) -> None:
    """Render a single client's report — the fast loop while editing the template."""
    config = BatchConfig(
        period=period,
        output_dir=output,
        concurrency=1,
        only=[client],
        brand=brand,
        keep_html=keep_html,
    )

    async def _run() -> BatchResult:
        backend = LocalSource()
        try:
            return await run_batch(backend, config)
        finally:
            await backend.aclose()

    try:
        result = asyncio.run(_run())
    except KeyError as exc:
        raise typer.BadParameter(str(exc)) from exc

    for outcome in result.outcomes:
        status = "[green]ok[/green]" if outcome.succeeded else f"[red]{outcome.status}[/red]"
        console.print(
            f"{status}  {outcome.path}  ·  {outcome.pages} pages  ·  "
            f"{outcome.size_bytes / 1024:.0f} KB  ·  {outcome.total_ms:.0f} ms"
        )
        if outcome.failures:
            console.print(f"[red]{outcome.failures}[/red]")
    if result.failed:
        raise typer.Exit(code=1)


@app.command()
def verify(
    directory: Path = typer.Argument(Path("output"), help="Directory containing a finished batch"),
) -> None:
    """Re-open a finished batch and confirm every PDF is readable and non-empty."""
    from pypdf import PdfReader

    pdfs = sorted(directory.glob("*.pdf"))
    if not pdfs:
        console.print(f"[red]No PDFs found in {directory}[/red]")
        raise typer.Exit(code=1)

    bad: list[str] = []
    for path in pdfs:
        try:
            reader = PdfReader(str(path))
            text = "".join(page.extract_text() or "" for page in reader.pages)
            if len(reader.pages) < 4 or len(text.strip()) < 500:
                bad.append(f"{path.name}: {len(reader.pages)} pages, {len(text.strip())} chars")
        except Exception as exc:
            bad.append(f"{path.name}: {type(exc).__name__}")

    console.print(f"Checked [bold]{len(pdfs)}[/bold] PDFs in {directory}")
    if bad:
        console.print(f"[red]{len(bad)} problem file(s):[/red]")
        for line in bad[:20]:
            console.print(f"  {line}")
        raise typer.Exit(code=1)
    console.print("[green]All files readable, paginated, and non-empty.[/green]")


if __name__ == "__main__":
    app()
