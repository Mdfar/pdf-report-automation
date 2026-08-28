"""Run records.

Every batch writes two artefacts next to the PDFs:

* `manifest.csv` — one row per report: status, page count, size, per-stage
  timings, and the exact validation failure if there was one. This is the file
  an operations team reconciles against, and the file that answers "did the
  Whitfield household's report actually go out?" three months later.
* `run_summary.json` — machine-readable totals for the benchmark and CI.
"""

from __future__ import annotations

import csv
import json
import platform
import sys
from datetime import UTC, datetime
from pathlib import Path

from .pipeline import BatchResult

MANIFEST_COLUMNS = [
    "client_id",
    "client_name",
    "household",
    "advisor",
    "status",
    "file",
    "pages",
    "size_bytes",
    "attempts",
    "fetch_ms",
    "render_ms",
    "pdf_ms",
    "validate_ms",
    "total_ms",
    "failures",
]


def write_manifest(result: BatchResult, destination: Path) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=MANIFEST_COLUMNS)
        writer.writeheader()
        for outcome in result.outcomes:
            writer.writerow(
                {
                    "client_id": outcome.client_id,
                    "client_name": outcome.client_name,
                    "household": outcome.household,
                    "advisor": outcome.advisor,
                    "status": outcome.status,
                    "file": outcome.path.name if outcome.path else "",
                    "pages": outcome.pages,
                    "size_bytes": outcome.size_bytes,
                    "attempts": outcome.attempts,
                    "fetch_ms": outcome.fetch_ms,
                    "render_ms": outcome.render_ms,
                    "pdf_ms": outcome.pdf_ms,
                    "validate_ms": outcome.validate_ms,
                    "total_ms": outcome.total_ms,
                    "failures": outcome.failures,
                }
            )
    return destination


def summary_dict(result: BatchResult) -> dict:
    return {
        "period": result.period,
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "reports_requested": len(result.outcomes),
        "reports_ok": len(result.succeeded),
        "reports_failed": len(result.failed),
        "pages_total": result.total_pages,
        "bytes_total": result.total_bytes,
        "wall_seconds": result.wall_seconds,
        "startup_seconds": result.startup_seconds,
        "steady_seconds": result.steady_seconds,
        "reports_per_minute": result.reports_per_minute,
        "steady_reports_per_minute": result.steady_reports_per_minute,
        "mean_report_ms": result.mean_ms,
        "concurrency": result.concurrency,
        "browsers": result.browsers,
        "brand": result.brand,
        "environment": {
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "processor": platform.processor() or "unknown",
        },
    }


def write_summary(result: BatchResult, destination: Path) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(summary_dict(result), indent=2), encoding="utf-8")
    return destination
