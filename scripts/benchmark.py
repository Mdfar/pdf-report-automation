"""Concurrency sweep.

Answers the only performance question that matters operationally: how many
reports should be in flight at once on this machine? Runs the same batch at a
range of concurrency levels and reports wall time, throughput, and the point
where adding workers stops helping.

    python scripts/benchmark.py --clients 40 --levels 1,2,4,8,12
    python scripts/benchmark.py --clients 220 --levels 8 --out docs/benchmark.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import platform
import shutil
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from reportgen.manifest import summary_dict  # noqa: E402
from reportgen.pipeline import BatchConfig, run_batch  # noqa: E402
from reportgen.sources import LocalSource  # noqa: E402


async def _one_level(period: str, clients: int, concurrency: int) -> dict:
    workdir = Path(tempfile.mkdtemp(prefix=f"bench-c{concurrency}-"))
    try:
        source = LocalSource()
        config = BatchConfig(
            period=period,
            output_dir=workdir,
            concurrency=concurrency,
            limit=clients,
        )
        result = await run_batch(source, config)
        await source.aclose()
        summary = summary_dict(result)
        summary["seconds_per_report"] = round(result.steady_seconds / max(len(result.outcomes), 1), 3)
        return summary
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


async def main_async(args: argparse.Namespace) -> dict:
    levels = [int(x) for x in args.levels.split(",")]
    runs: list[dict] = []

    print(f"\nBenchmark · {args.clients} clients · {args.period} · {platform.platform()}\n")
    header = (
        f"{'workers':>8}  {'browsers':>9}  {'startup':>8}  {'render (s)':>11}  "
        f"{'reports/min':>12}  {'s/report':>9}  {'ok':>7}"
    )
    print(header)
    print("-" * len(header))

    for level in levels:
        summary = await _one_level(args.period, args.clients, level)
        runs.append(summary)
        print(
            f"{level:>8}  {summary['browsers']:>9}  {summary['startup_seconds']:>8.1f}  "
            f"{summary['steady_seconds']:>11.1f}  {summary['steady_reports_per_minute']:>12.1f}  "
            f"{summary['seconds_per_report']:>9.3f}  "
            f"{summary['reports_ok']}/{summary['reports_requested']:>4}"
        )

    best = max(runs, key=lambda r: r["steady_reports_per_minute"])
    print(
        f"\nFastest: {best['concurrency']} workers at {best['steady_reports_per_minute']:.1f} reports/min "
        f"({best['seconds_per_report']:.3f}s per report)."
    )

    payload = {
        "benchmarked_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "period": args.period,
        "clients": args.clients,
        "environment": runs[0]["environment"] if runs else {},
        "runs": runs,
        "best": {
            "concurrency": best["concurrency"],
            "reports_per_minute": best["steady_reports_per_minute"],
            "seconds_per_report": best["seconds_per_report"],
        },
    }

    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(f"Wrote {out}")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Concurrency sweep for the report pipeline.")
    parser.add_argument("--period", default="2026-Q2")
    parser.add_argument("--clients", type=int, default=40)
    parser.add_argument("--levels", default="1,2,4,8,12")
    parser.add_argument("--out", default="docs/benchmark.json")
    asyncio.run(main_async(parser.parse_args()))


if __name__ == "__main__":
    main()
