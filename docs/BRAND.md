# Brand system

The report has no colours of its own. Every hue, typeface, mark, and disclosure
paragraph comes from a `Brand`, and nothing outside `reportgen/brands/` decides
what a document looks like.

```bash
reportgen run 2026-Q2                    # meridian (default)
reportgen run 2026-Q2 --brand farhad     # same 220 reports, different firm
```

Both brands render the full book of 220 clients with zero validation failures.
That is the point of shipping two: a theming layer that has only ever rendered
one theme has not been tested, it has been asserted.

---

## Meridian Wealth Partners — the default

A fictional private-client advisory firm, built on the conventions institutional
client reporting actually uses.

| | |
| --- | --- |
| Structural colour | `#0A2540` deep navy |
| Accent | `#B0894B` muted gold |
| Supporting | `#2F5D8C` slate blue, `#7C8B99` grey, `#C9D2DA` pale grey |
| Signals | `#1B6B4A` positive, `#A33A31` negative |
| Display | Georgia → Times New Roman → Liberation Serif |
| Data and UI | Helvetica Neue → Arial → Liberation Sans |
| Mark | A globe crossed by a meridian, the meridian line extended past the sphere in gold |

The identity is deliberately restrained: one accent, hairline rules, serif
display against sans data, tabular figures everywhere. Gold appears only on the
period, the rule under the cover title, the benchmark series, and the meridian
line itself — four places in a five-page document.

**Fictional on purpose.** A demonstration report must never be mistakable for a
real firm's real statement. The name, the address, the CRD number, the fund
family, and all 220 clients are invented.

## Farhad Mohammad — Automation Engineering

The second brand exists to prove the first one is not hard-coded, so it differs
structurally rather than cosmetically: a sans display face where Meridian uses a
serif, graphite where Meridian uses navy, and a signal teal where Meridian uses
gold.

| | |
| --- | --- |
| Structural colour | `#15191E` graphite |
| Accent | `#0E7C66` signal teal |
| Supporting | `#3D474F` slate, `#9CCBBF` pale teal, `#CFD7DC` mist |
| Signals | `#0E7C66` positive, `#B4551F` burnt orange negative |
| Display | Helvetica Neue → Arial → Liberation Sans |
| Data and UI | the same stack — a single-family identity |
| Mark | A geometric F whose middle arm runs forward into an arrowhead: records moving through a pipeline |

Its disclosures are rewritten too: this brand's documents say plainly that they
are pipeline output demonstrating batch generation, not client statements.

---

## What a brand owns, and what it does not

A `Brand` owns **presentation**: name, tagline, mark, address block,
registration line, report title, palette, asset-class fills, both typefaces, and
the disclosure paragraphs.

A brand does **not** own the data. Fund names still read `Meridian Core US
Equity Index` under either brand, because the fund family belongs to the
custodial system the pipeline reads from — a reporting firm renders whatever
instruments its custodian reports. Presentation and source data are separate
concerns and the boundary is deliberate.

Rebranding also must never move a number. A test asserts that the ending value,
the period return, and the full holdings list are identical across brands for
the same client.

## Adding a brand

Add one module to `reportgen/brands/` and register it:

```python
# reportgen/brands/acme.py
from . import Brand, SYNTHETIC_DATA_NOTICE

ACME = Brand(
    key="acme",
    name="Acme Capital",
    tagline="Institutional Advisory",
    report_title="Quarterly Portfolio Review",
    address_line="...",
    phone="...",
    web="...",
    registration="...",
    mark="<svg viewBox=\"0 0 48 48\">...</svg>",
    palette={...},          # every key in REQUIRED_PALETTE_KEYS
    asset_colors={...},     # one per asset class
    font_display="...",
    font_body="...",
    disclosures=[...],
)
```

Then add it to `_registry()` in `reportgen/brands/__init__.py`. The test suite
takes it from there: `tests/test_brands.py` is parameterised over every
registered brand and will check the palette is complete, the colours are valid
hex, the mark is a single well-formed SVG on a 48×48 viewBox, the font stacks
survive autoescaping, and the identity actually reaches the rendered page.

## The mark

Marks are inline SVG on a `0 0 48 48` viewBox, drawn to sit inside a 0.46in
solid square at the top of the cover. Constraints that matter at that size:

- No text inside the mark. At 33pt a lettered monogram is set by the browser's
  font fallback, not by you.
- Two or three elements maximum. An earlier version of the Meridian globe
  carried an equator line as well as the meridian ellipse; at print size it read
  as noise and was removed.
- Strokes no thinner than about 1.5 units, or they disappear on paper.
- The accent colour does the work — the white elements sit at partial opacity so
  the accent reads first.

## One bug worth knowing about

Jinja's autoescaping applies to the stylesheet include as well as the HTML. It
turned the quotes in `'Helvetica Neue', Helvetica, ...` into `&#39;`, which is
an invalid `font-family` declaration — so **every report silently fell back to
the browser's default serif and none of the brand typography rendered at all.**

It survived a long time because the fallback looked perfectly reasonable. It was
only caught when a second brand was added and its sans display face came out
serif too. The fix is to pass font stacks through `Markup`; the regression guard
is `test_font_stacks_survive_autoescaping`, which asserts `&#39;` never appears
in rendered output and that each brand's exact stack does.
