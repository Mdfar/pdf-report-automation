"""PDF rendering engine.

The expensive resource is the browser, not the page: launching Chromium costs
about a second, while a page is cheap. So the engine launches a small number of
browsers once per run and hands out a fixed pool of pages that worker tasks
borrow and return.

Why more than one browser: printing a page to PDF is CPU-bound work that
Chromium serializes inside a single browser process. Adding pages to one
browser therefore buys almost nothing — measured on this project, throughput
was flat from 1 to 16 pages in one browser. Adding *browsers* spreads the work
across cores. `browsers` is the parallelism knob that actually moves; `pages`
just keeps each browser busy.

Running headers and footers are supplied to Chromium's print pipeline rather
than drawn in the document, which is what makes "Page 3 of 5" possible at all —
the page count is not known until pagination happens.
"""

from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path

from playwright.async_api import Browser, Page, async_playwright

from .brands import Brand

MARGIN = {"top": "0.68in", "bottom": "0.58in", "left": "0in", "right": "0in"}

_HEADER = """
<div style="width:100%; font-family:{font}; font-size:7pt; color:{muted};
            padding:0.26in 0.62in 0 0.62in; -webkit-print-color-adjust:exact;">
  <div style="display:flex; justify-content:space-between; align-items:baseline;
              border-bottom:0.5pt solid {rule}; padding-bottom:3px;">
    <span style="letter-spacing:0.12em; text-transform:uppercase; color:{navy};">{firm}</span>
    <span>{household} &nbsp;·&nbsp; {period}</span>
  </div>
</div>
"""

_FOOTER = """
<div style="width:100%; font-family:{font}; font-size:7pt; color:{muted};
            padding:0 0.62in 0.22in 0.62in; -webkit-print-color-adjust:exact;">
  <div style="display:flex; justify-content:space-between; align-items:baseline;
              border-top:0.5pt solid {rule}; padding-top:4px;">
    <span>{report_id} &nbsp;·&nbsp; Confidential — prepared for {household}</span>
    <span>Page <span class="pageNumber"></span> of <span class="totalPages"></span></span>
  </div>
</div>
"""


def header_html(brand: Brand, household: str, period: str) -> str:
    return _HEADER.format(
        font=brand.font_body,
        muted=brand.palette["muted"],
        navy=brand.palette["navy"],
        rule=brand.palette["rule"],
        firm=brand.name,
        household=household,
        period=period,
    )


def footer_html(brand: Brand, report_id: str, household: str) -> str:
    return _FOOTER.format(
        font=brand.font_body,
        muted=brand.palette["muted"],
        rule=brand.palette["rule"],
        report_id=report_id,
        household=household,
    )


def default_browser_count(concurrency: int) -> int:
    """One browser per two workers, capped by the CPU count."""
    cores = os.cpu_count() or 4
    return max(1, min(concurrency, cores, (concurrency + 1) // 2))


class PdfEngine:
    """A pool of print-media pages spread across one or more Chromium processes."""

    def __init__(self, concurrency: int = 4, browsers: int | None = None) -> None:
        self.concurrency = max(1, concurrency)
        self.browsers = max(1, browsers or default_browser_count(self.concurrency))
        self._playwright = None
        self._browsers: list[Browser] = []
        self._pool: asyncio.Queue[Page] = asyncio.Queue()

    async def __aenter__(self) -> PdfEngine:
        self._playwright = await async_playwright().start()
        launches = [
            self._playwright.chromium.launch(
                args=["--disable-dev-shm-usage", "--font-render-hinting=none"],
            )
            for _ in range(self.browsers)
        ]
        self._browsers = list(await asyncio.gather(*launches))

        # Spread pages round-robin so every browser carries the same load.
        for index in range(self.concurrency):
            browser = self._browsers[index % self.browsers]
            context = await browser.new_context()
            page = await context.new_page()
            await page.emulate_media(media="print")
            await self._pool.put(page)
        return self

    async def __aexit__(self, *_exc) -> None:
        while not self._pool.empty():
            page = self._pool.get_nowait()
            await page.context.close()
        await asyncio.gather(*(browser.close() for browser in self._browsers))
        if self._playwright:
            await self._playwright.stop()

    @asynccontextmanager
    async def _page(self):
        page = await self._pool.get()
        try:
            yield page
        finally:
            self._pool.put_nowait(page)

    async def render(
        self,
        html: str,
        destination: Path,
        *,
        brand: Brand,
        household: str,
        period: str,
        report_id: str,
    ) -> Path:
        destination.parent.mkdir(parents=True, exist_ok=True)
        async with self._page() as page:
            await page.set_content(html, wait_until="load")
            await page.pdf(
                path=str(destination),
                format="Letter",
                print_background=True,
                prefer_css_page_size=False,
                display_header_footer=True,
                header_template=header_html(brand, household, period),
                footer_template=footer_html(brand, report_id, household),
                margin=MARGIN,
            )
        return destination
