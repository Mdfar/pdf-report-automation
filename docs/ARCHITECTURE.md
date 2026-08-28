# Architecture

The decisions worth explaining, and what each one cost or bought.

## Shape of the pipeline

```mermaid
flowchart LR
    A[Portfolio API<br/>paginated, authenticated] -->|httpx + retries| B[Pydantic models]
    B --> C[pandas analytics<br/>Modified Dietz, drift, history]
    C --> D[Narrative<br/>rule-based, deterministic]
    C --> E[Inline SVG charts]
    D --> F[Jinja2 template<br/>+ print stylesheet]
    E --> F
    F --> G[Chromium via Playwright<br/>header/footer, page numbers]
    G --> H[Validator<br/>reopen, extract text, assert]
    H -->|pass| I[output/*.pdf]
    H -->|fail| J[manifest row with the failing check]
    I --> K[manifest.csv + run_summary.json]
    J --> K
```

Each stage is a module with one job, and the stage boundaries are the places failure is handled.

## Why Chromium and not a PDF library

ReportLab and fpdf draw PDFs directly: you place a rectangle at coordinates, then another, and you
own pagination forever. That is fine for a fixed-layout form and miserable for a document whose
tables change length per client.

Rendering HTML through Chromium means the layout engine handles pagination, table headers repeating
across page breaks, keeping rows and blocks whole, and text flow — all declaratively, in CSS:

```css
thead { display: table-header-group; }              /* repeat headers across pages */
tr { break-inside: avoid; }                          /* never split a row */
.disclosures { break-inside: avoid; }                /* never orphan the last line */
```

The costs are real and worth naming: a browser in the dependency tree (~1 s per report, and the
Docker image is built on Playwright's), and font availability becomes a deployment concern.

WeasyPrint is the serious alternative — no browser, pure Python. It was passed over because its CSS
support lags on flexbox and print edge cases, and because Chromium's `page.pdf()` supplies running
header/footer templates with `.pageNumber` and `.totalPages`, which is the only clean way to number
pages when the count is not known until the document paginates.

## Why the charts are hand-written SVG

matplotlib would have been fewer lines. It also means a raster image at some chosen DPI, a temp file
or an in-memory buffer per chart, a second styling system to keep in sync with the stylesheet, and a
heavy import in every worker.

Emitting SVG strings directly gives vector output that stays sharp at any zoom, colours that come
from the same brand definition as the rest of the report, deterministic markup (identical input produces
an identical byte string, which makes charts diffable), and no binary dependency at all.

The one sharp edge, learned the hard way: **an SVG's `viewBox` width must match the CSS pixel width
of the column it renders into.** Get it wrong and the browser scales the whole drawing uniformly,
including the type — the first draft rendered axis labels at roughly 4pt because a 700-unit chart
was placed in a 438px column. `charts.py` documents the column widths, and a test asserts each
chart's viewBox against them.

## Why one Chromium is launched, and then a few more

Launching a browser costs about a second; rendering a page costs milliseconds. So the engine launches
browsers once per run and pools pages that workers borrow and return.

Measurement then contradicted the obvious next step. Adding *pages* to a single browser did nothing —
throughput was flat from 1 to 16 — because printing to PDF is CPU-bound work Chromium serializes
inside a browser process. Spreading pages across browser *processes* helps, but only up to about
four workers on a laptop before scheduling overhead wins. That measurement is why
`PdfEngine(concurrency, browsers)` exists as two separate knobs, why `browsers` defaults to one per
two workers, and why the benchmark reports steady-state throughput with startup excluded — including
browser launch made a 40-report sweep look like concurrency was actively harmful.

## Why the validator reads the text layer

The failure mode that matters is not a crash. It is a report that renders perfectly and says the
wrong thing: last quarter's benchmark, a name that never got substituted, a table that silently came
back empty. Those produce a normal-looking file of normal size.

So validation reopens each PDF and asserts the *content* against the source data — name, household,
advisor, period, report ID, ending value, every ticker — plus structural checks (page count, no
blank pages, readable, above a size floor) and a scan for template debris.

Two details that only surface once you try it:

- Word boundaries matter. A naive `"nan" in text` check fails every joint account in the book,
  because "Joint Tenants" contains the substring.
- The `<title>` element never reaches the text layer, so a check that happens to match against it
  proves nothing about what the client will see. One test corrupts a visible element specifically to
  avoid that trap.

`StrictUndefined` on the Jinja environment closes the same gap earlier: a missing context variable
raises at render time instead of quietly producing an empty cell.

## Why failure is per report

`run_batch` isolates each report. One client with an unparseable payload produces one `error` row in
the manifest and one retry; the other 219 still ship. The alternative — one exception aborting the
run — means a quarter-end batch dies at report 187 and someone has to work out what was already
written. A test asserts this: a source that raises for one client still returns two successes and one
recorded failure.

## Why the mock API is deliberately awkward

It requires an API key, paginates at 100, adds latency, and can be told to fail a percentage of
requests. A source layer that has only ever been tested against a cooperative server is a source
layer whose retry logic has never run. `PORTFOLIO_API_FLAKY_RATE=0.08` makes roughly half the fetches
in a batch hit at least one `503` and recover, on a real socket.

The retry policy is narrow on purpose: transport errors and `429`/`5xx` are retried with exponential
backoff and jitter; `401` and `404` are raised immediately, because retrying a permanent error only
delays the failure by four seconds.

## Why there are two brands

`reportgen/brands/` holds one module per firm identity — palette, mark, typefaces, disclosures —
and the brand is threaded through the renderer, the charts, and the print engine as a parameter.
No module outside that directory holds a colour or a firm name.

The second brand is not decoration. A theming layer that has only ever rendered one theme has been
asserted, not tested, and the bug below is exactly what hides in one. Both brands render the full
220-client book with zero validation failures, and a test asserts that rebranding changes
presentation only: the ending value, the period return, and the holdings list must be identical
across brands for the same client.

A brand deliberately does not own the data. Fund names still read `Meridian Core US Equity Index`
under either identity, because the fund family belongs to the custodial system, not to the firm
doing the reporting.

## The bug that hid behind a reasonable fallback

Jinja's autoescaping applies to the stylesheet include as well as the HTML. It turned the quotes in
`'Helvetica Neue', Helvetica, ...` into `&#39;`, producing an invalid `font-family` declaration — so
**every report silently fell back to the browser's default serif and none of the intended typography
rendered at all.**

It survived because the fallback looked fine. Chromium's default serif is a perfectly respectable
face for a financial statement, so nothing looked broken; the serif-display-against-sans-data
pairing simply never happened. It surfaced only when a second brand was added and its *sans* display
face came out serif too — a difference that could not be explained away.

Two lessons made it into the code. Font stacks now pass through `Markup`, since they are internal
constants rather than user input. And `test_font_stacks_survive_autoescaping` asserts that `&#39;`
never appears in rendered output and that each brand's exact stack does, because the failure mode
here is silence, not an exception.

## Determinism

The synthetic book is seeded, so the same period produces byte-identical inputs on every machine.
That is what makes the benchmark meaningful, the samples stable, and the tests able to assert on
specific clients. The narrative generator is rule-based for the same reason plus a stronger one: a
firm cannot ship client-facing performance commentary that rewords itself between runs.

## What was left out

- **Delivery.** The pipeline stops at validated files plus a manifest. Emailing 220 documents should
  be a separate, deliberate step after a human has read the manifest.
- **Scheduling.** Cron, Airflow, or a queue belongs outside a tool whose job is one batch.
- **Incremental runs.** Every run regenerates everything. At 64 seconds for the full book, caching
  would add state and bugs to save nothing.
- **GIPS-compliant returns.** Modified Dietz is the standard approximation; true daily-valued
  time-weighted return needs daily valuations this dataset does not model.
