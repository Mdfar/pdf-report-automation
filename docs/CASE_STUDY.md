# Case Study — PDF Report Generation Automation

**Industry:** Financial services / client reporting
**Stack:** Python 3.11+, Playwright (Chromium), Jinja2, pandas, Pydantic, FastAPI, pypdf, Docker
**Role:** Sole engineer — architecture, implementation, testing, documentation
**Source:** https://github.com/Mdfar/pdf-report-automation

---

## The situation

An advisory firm owes every client a quarterly performance report: portfolio value, returns against
a blended benchmark, allocation against target, a full holdings breakdown, and commentary specific
to that household. Two hundred-plus of them, every quarter.

Done by hand it takes three analysts most of a week — pulling figures out of the portfolio system,
rebuilding charts in a spreadsheet, pasting the result into a Word template, and reformatting
whatever broke. The cost is not just the week. Nobody can proofread two hundred documents, so the
errors that matter ship: a stale benchmark, one client's name in another client's header, a chart
that quietly did not get updated.

## The constraint that shaped the design

Generating documents fast is the easy half. The hard half is knowing they are correct.

A file-size check passes a report with the wrong client's name on it. A "did it crash" check passes
a report with `{{ client.full_name }}` printed on the cover. Any automation that ships client-facing
financial documents has to answer a harder question than "did it run" — it has to answer "is every
one of these right", for all two hundred, without a human reading them.

That requirement drove the architecture more than throughput did.

## What I built

A command-line pipeline that pulls from the portfolio API and produces validated, print-quality PDFs:

- **Data layer** — paginated, authenticated `httpx` client with exponential backoff on transient
  failures and immediate failure on permanent ones. Every payload is parsed into typed Pydantic
  models, so malformed data fails at the boundary rather than rendering as a blank cell.
- **Analytics** — pandas computes period return via **Modified Dietz** (so a mid-quarter contribution
  does not read as investment performance), year-to-date and trailing returns against a blended
  benchmark, allocation drift versus the client's target model, five quarters of history, and
  holdings consolidated across all of a household's accounts.
- **Personalized narrative** — a summary paragraph assembled from each client's own figures, so two
  hundred reports read as two hundred letters. Rule-based and deterministic on purpose: client-facing
  performance commentary cannot reword itself between runs.
- **Document** — one Jinja2 template and a print-first stylesheet, with four chart types generated as
  inline SVG (twelve-month growth line, allocation donut, diverging drift bars, grouped quarterly
  columns). Vector output, no image files, no second styling system.
- **Print engine** — Chromium via Playwright, launched once per run with a pool of pages, and running
  headers and footers passed to the print pipeline so every page carries the client, the period, and
  "Page 3 of 5".
- **Validator** — every finished PDF is reopened, its text layer extracted, and checked against the
  data it was built from: client name, household, advisor, period, report ID, ending value, and every
  ticker in the holdings table — plus page count, blank-page detection, and a scan for template
  debris and `NaN`/`None` leakage.
- **Manifest** — one CSV row per report with status, page count, size, per-stage timings, and the
  exact failing check. This is what an operations team reconciles before anything is sent.
- **Brand system** — name, mark, palette, typefaces, and disclosures all live in one module per
  firm; nothing else in the codebase holds a colour. Two ship, and both render the full 220-client
  book with zero failures, because a theming layer that has only rendered one theme is untested.

## Results

Measured on the full book of 220 synthetic clients, on an AMD Ryzen laptop running Windows 11:

| | Manual process | This pipeline |
| --- | --- | --- |
| Time for a full 220-client batch | ~3 analysts × 5 days | **61 seconds** |
| Per report | ~30 minutes of analyst time | **0.28 seconds** |
| Reports verified before sending | Spot checks | **All 220, every field** |
| Validation failures in the run | — | **0 of 220** |
| Output | 220 documents | 220 documents, 964 pages, plus a reconciliation manifest |

Against the REST API with a fault-injection rate of 8%, 12 of 25 fetches hit a `503` and recovered
transparently through the retry layer; zero reports failed.

The test suite is 64 tests. Beyond the arithmetic (every client's beginning value + flows + gain
reconciles to their ending value to the cent), it includes deliberately corrupted reports — wrong
client, truncated file, unrendered template markup — asserting the validator rejects each one. A
validator nobody has tried to fool is a validator nobody should trust.

## Three decisions worth explaining

**Chromium instead of a PDF drawing library.** ReportLab means owning pagination by hand forever,
which is fine for a fixed form and miserable for tables whose length changes per client. Rendering
HTML lets CSS handle repeating table headers across page breaks, keeping rows whole, and never
orphaning the disclosures block. The cost — a browser in the dependency tree, about a second per
report — was worth it.

**Concurrency measured, not assumed.** The intuitive move is more workers. Measurement showed
throughput flat from 1 to 16 pages inside a single browser, because Chromium serializes PDF printing
per process; and past four workers, spread across browser processes, scheduling overhead makes it
worse. The engine ended up with two separate knobs and a default that reflects what the numbers
actually said. The first benchmark was also wrong in an instructive way: it counted browser startup
in wall time, which made concurrency look actively harmful on short runs.

**Validation reads content, not bytes.** The specific bug this catches is the one that does not look
like a bug — a perfectly-formed PDF that says the wrong thing. Two traps surfaced while building it:
a naive `"nan"` substring check fails every *Joint Tenants* account in the book, and the HTML
`<title>` never reaches the PDF text layer, so a check that matches against it proves nothing.

## The bug that proves the point

Jinja's autoescaping applied to the stylesheet as well as the HTML, turning the quotes in
`'Helvetica Neue', Helvetica, ...` into `&#39;`. That is an invalid `font-family` declaration, so
every report silently fell back to the browser's default serif and none of the intended typography
ever rendered.

It survived for the whole build because the fallback looked entirely reasonable — a respectable
serif on a financial statement, nothing visibly broken. It was caught only when a second brand was
added and its *sans* display face also came out serif, a difference that could not be explained
away.

This is precisely the class of failure the project is about: not a crash, but a document that looks
correct and is not. The fix was one line; the guard is a test asserting `&#39;` never reaches
rendered output, because the failure mode here is silence.

## What a real engagement would add

Delivery (email or portal upload, gated on manifest review), scheduling, a run history database, and
GIPS-compliant daily time-weighted returns if the firm is performance-audited. All deliberately out
of scope here: this repository is the generation and verification core, which is the part that is
hard to get right.

## About the numbers

Everything in the results table above was measured by running the code in this repository; each run
writes its own `run_summary.json`. The manual baseline is the client scenario the project is modelled
on, not something measured here.

Meridian Wealth Partners is a **fictional firm**, the fund family is invented, and all 220 clients,
their holdings, and their performance figures are synthetic and generated from a fixed seed. Nothing
in this project is real financial data or advice.
