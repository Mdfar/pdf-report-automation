# PDF Report Generation Automation

Batch-generates personalized, print-quality client reports from a REST API — and validates every
single one before it is allowed to ship.

Built around a wealth-management quarterly statement, because that document is the hard case: it
mixes narrative, four kinds of chart, tables that change length per client, running headers with
page numbers, and figures that have to reconcile to the cent. The same pipeline shape covers
invoices, certificates, policy documents, and any other "generate N personalized documents" job.

**Measured on the full synthetic book of 220 clients:**

| | |
| --- | --- |
| Reports generated | **220 of 220** |
| Pages written | 964 |
| Wall time | **60.9 seconds** (0.28 s per report) |
| Throughput | 217 reports/minute |
| Validation failures | **0** |
| Hardware | AMD Ryzen laptop, Windows 11, Python 3.13, 4 workers / 2 Chromium processes |

The same book renders under a second brand — `--brand farhad`, 220 of 220, 951
pages, 58.4 s — because nothing outside `reportgen/brands/` decides what a
report looks like.

Reproduce it with `reportgen run 2026-Q2 --concurrency 4`; the run writes its own
`output/run_summary.json` with these figures for your machine.

![Executive summary page](samples/report-page-2.png)

---

## The problem this solves

An advisory firm owes every client a quarterly performance report. Two hundred of them, each one
different, each one containing numbers that must be right. Done by hand, it is a week of three
analysts copying figures between a portfolio system, a spreadsheet, and a Word template — and the
errors it produces are the embarrassing kind: last quarter's benchmark, the wrong client's name in
a header, a chart that never got updated.

The bottleneck is not typing speed. It is that nobody can verify 200 documents by eye, so mistakes
ship. This pipeline attacks both halves: it generates the documents, and then it proves each one is
correct before anyone sees it.

## How it works

```
REST API ──▶ Pydantic models ──▶ pandas analytics ──▶ Jinja2 + print CSS ──▶ Chromium ──▶ PDF
   │                                     │                     │                          │
 retries,                          Modified Dietz,       inline SVG charts,           validator
 pagination,                        allocation drift,     running header/footer,      (text layer)
 auth                               5-quarter history     page numbers                     │
                                                                                     manifest.csv
```

1. **Fetch** — paginated, authenticated pulls from the portfolio API, with backoff retries on
   transient failures and no retries on permanent ones.
2. **Model** — every payload is parsed into typed Pydantic models, so bad data fails at the boundary
   instead of rendering as an empty table cell.
3. **Compute** — pandas turns raw valuations into the reported figures: period return by Modified
   Dietz, year-to-date and trailing returns against a blended benchmark, allocation drift versus
   target, five quarters of history, holdings consolidated across accounts.
4. **Narrate** — a short summary paragraph is assembled from each client's own numbers, so 220
   reports read as 220 letters. Rule-based and deterministic: client-facing performance commentary
   cannot be allowed to reword itself between runs.
5. **Render** — one Jinja2 template plus a print-first stylesheet. Charts are generated as inline
   SVG, so they stay vector-sharp in the PDF and add no binary dependency.
6. **Print** — Chromium via Playwright, with running headers and footers passed to the print
   pipeline (the only way to get "Page 3 of 5" — the page count does not exist until pagination).
7. **Validate** — every PDF is reopened, its text extracted, and checked against the data it was
   built from.
8. **Record** — `manifest.csv` gets one row per report with status, page count, size, per-stage
   timings, and the exact failure text if there was one.

Details and the reasoning behind each choice: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Brands

The report has no colours of its own. Name, mark, palette, typefaces, and disclosures all come
from a `Brand`, and two ship in the box:

```bash
reportgen run 2026-Q2                    # Meridian Wealth Partners (default)
reportgen run 2026-Q2 --brand farhad     # same 220 reports, different firm
```

Both render the full book with zero validation failures. Adding a third means adding one module
to `reportgen/brands/` — the test suite is parameterised over the registry and will immediately
check the new brand's palette, mark, font stacks, and rendered output. See
[docs/BRAND.md](docs/BRAND.md).

## Validation: what "zero formatting errors" actually means

A byte-count check passes a report that has the wrong client's name on it. So each finished PDF is
reopened and checked for:

- the client's name, household, advisor, period label, report ID, and ending value present in the
  text layer
- no unrendered template markup (`{{ ... }}`), `NaN`, `None`, or undefined variables
- every ticker in the holdings table actually reaching the page
- page count within range, no effectively blank pages, file readable and above a size floor

Failures are recorded per check, so the manifest says *what* was wrong. The test suite proves the
validator has teeth: it renders deliberately corrupted reports — wrong client, truncated file,
template markup left in the body — and asserts each one is rejected.

## Quickstart

```bash
git clone https://github.com/Mdfar/pdf-report-automation.git
cd pdf-report-automation
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt && pip install -e .
python -m playwright install chromium

reportgen preview 2026-Q2 --client CLI-0007             # one report, ~1 second
reportgen run 2026-Q2 --concurrency 4                   # the full book of 220
```

Or with Docker, which also boots the mock API and runs the batch against it over HTTP:

```bash
docker compose up --build
```

### Against the REST API

```bash
make api                                                # serves the mock API on :8000
reportgen run 2026-Q2 --source api --concurrency 4
```

The mock API requires an `X-API-Key`, paginates, adds latency, and can be told to fail a share of
requests so the retry path is exercised on a real socket:

```bash
PORTFOLIO_API_FLAKY_RATE=0.08 make api
```

On a 25-report run against that setting, 12 fetches hit a `503` and recovered transparently; zero
reports failed.

## Commands

| Command | What it does |
| --- | --- |
| `reportgen run 2026-Q2` | Generate the full batch. `--source api`, `--concurrency`, `--brand`, `--limit`, `--out`, `--keep-html` |
| `reportgen preview 2026-Q2 --client CLI-0007` | One report plus its HTML — the fast loop while editing the template |
| `reportgen verify output` | Re-open a finished batch and confirm every file is readable and paginated |
| `python scripts/benchmark.py` | Concurrency sweep, writes `docs/benchmark.json` |
| `python scripts/make_samples.py` | Refresh the committed examples in `samples/` |
| `make test FAST=1` | Test suite without the browser-backed tests |

## Performance

Steady-state throughput, browser startup excluded, 40 reports per level:

| Workers | Browsers | Reports/min | s per report |
| ---: | ---: | ---: | ---: |
| 1 | 1 | 168.5 | 0.356 |
| 2 | 1 | 184.2 | 0.326 |
| **4** | **2** | **191.3** | **0.314** |
| 6 | 3 | 181.8 | 0.330 |
| 8 | 4 | 178.5 | 0.336 |
| 12 | 6 | 166.5 | 0.360 |

The honest read: concurrency buys about 13%, and past four workers it costs. Chromium's PDF print
path is already CPU-hungry and multi-threaded internally, so a single laptop saturates early. The
knob that matters on bigger hardware is `--concurrency` (which scales browser processes with it);
the knob that does not is adding more pages to one browser, which is why the engine spreads pages
across browser processes instead.

Per-report time is dominated by Chromium (~1.0 s), then validation (~0.27 s, reopening and
extracting text from 4–5 pages). Template rendering is ~10 ms and data fetch is noise.

## Samples

Four committed examples, chosen to stress the template rather than flatter it — see
[samples/INDEX.md](samples/INDEX.md).

| Page | |
| --- | --- |
| [Cover](samples/report-page-1.png) | Masthead, period, portfolio value, accounts included |
| [Executive summary](samples/report-page-2.png) | Narrative, KPI row, 12-month growth chart, performance and activity tables |
| [Allocation](samples/report-page-3.png) | Donut, drift bars, five-quarter return columns, rebalancing note |
| [Holdings](samples/report-page-4.png) | Consolidated positions, income and fees, relationship summary |
| [Disclosures](samples/report-page-5.png) | Kept whole so it never orphans onto a near-empty page |
| [Second brand](samples/brand-farhad-page-1.png) | The same client under `--brand farhad` — same numbers, different firm |

## Project layout

```
reportgen/
  brands/         one module per firm identity: palette, mark, type, disclosures
  models.py       typed domain models — the boundary bad data cannot cross
  sources.py      LocalSource and HttpSource behind one protocol
  metrics.py      Modified Dietz, allocation drift, quarterly history
  narrative.py    deterministic per-client summary prose
  charts.py       inline SVG: line, donut, diverging bars, grouped columns
  templates/      report.html.j2 and the print stylesheet
  render.py       Jinja environment and context assembly
  pdf.py          Chromium pool, running header/footer, page numbers
  validate.py     post-render checks against source data
  pipeline.py     async batch orchestration, per-report failure isolation
  manifest.py     manifest.csv and run_summary.json
  cli.py          run / preview / verify
mock_api/         FastAPI stand-in for the custodial system + the synthetic book
tests/            64 tests, browser-backed ones marked `slow`
```

## Adapting it

- **Different firm** — add a module to `reportgen/brands/`; see [docs/BRAND.md](docs/BRAND.md).
- **Different document** — replace `templates/report.html.j2`. The pipeline does not care what the
  HTML says, only that it renders.
- **Different data source** — implement `list_client_ids` and `fetch_client` (see
  `sources.PortfolioSource`); nothing else changes.
- **Delivery** — the pipeline stops at validated files on disk plus a manifest. Emailing or
  uploading them is a separate step on purpose: you want the manifest reviewed before 220 documents
  leave the building.

## Notes and limits

- All data is synthetic and deterministic (`mock_api/generator.py`, seeded). **Meridian Wealth
  Partners is a fictional firm**, the fund family is invented, and every client, holding, and
  performance figure is fabricated. Nothing here is real financial data or advice.
- Returns use Modified Dietz, the standard approximation for a period with external cash flows. A
  production engagement subject to GIPS would want true daily-valued time-weighted returns.
- Fonts fall back through Georgia/Liberation Serif and Helvetica/Liberation Sans. The Dockerfile
  installs both families so Linux output matches what the template was designed against; render on
  a box without them and the layout will shift. (Jinja autoescaping once mangled the quotes in
  those stacks and dropped every report to the browser's default serif — see
  [docs/BRAND.md](docs/BRAND.md); there is now a test for it.)
- No delivery, no scheduler, no persistence beyond the manifest — deliberately out of scope.

Licensed under the Apache License 2.0.
