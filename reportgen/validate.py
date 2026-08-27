"""Post-render validation.

Nothing leaves the pipeline unchecked. Every generated PDF is reopened, its
text extracted, and asserted against the data it was built from. This is the
difference between "the batch finished" and "the batch is correct" — a template
regression that drops a client's name or leaves an unrendered `{{ ... }}` on
page two produces a file of perfectly normal size that a byte-count check would
happily pass.

Failures are reported per check so the manifest says *what* was wrong, not just
that something was.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from pypdf import PdfReader

from .metrics import ClientMetrics
from .models import Client, ReportPeriod

MIN_BYTES = 30_000
MIN_PAGES = 4
MAX_PAGES = 12

# Debris that means the template failed rather than the data being unusual.
# Word boundaries matter: "Joint Tenants" contains "nan", and a naive substring
# check fails every joint account in the book.
JUNK_PATTERNS = [
    (re.compile(r"\{\{|\}\}|\{%"), "unrendered template markup"),
    (re.compile(r"\bnan\b|\bNaN\b"), "NaN value"),
    (re.compile(r"\bNone\b"), "Python None"),
    (re.compile(r"\bUndefined\b"), "undefined Jinja variable"),
    (re.compile(r"\$\s*,"), "malformed currency"),
]


@dataclass(frozen=True)
class Check:
    name: str
    passed: bool
    detail: str = ""


@dataclass
class ValidationResult:
    path: Path
    checks: list[Check] = field(default_factory=list)
    pages: int = 0
    size_bytes: int = 0

    @property
    def ok(self) -> bool:
        return all(check.passed for check in self.checks)

    @property
    def failures(self) -> list[Check]:
        return [check for check in self.checks if not check.passed]

    @property
    def failure_summary(self) -> str:
        return "; ".join(f"{c.name}: {c.detail}" for c in self.failures)


def _normalize(text: str) -> str:
    """Collapse the whitespace and line breaks the PDF text layer introduces."""
    return re.sub(r"\s+", " ", text)


def validate_pdf(
    path: Path,
    client: Client,
    period: ReportPeriod,
    metrics: ClientMetrics,
    report_id: str,
) -> ValidationResult:
    result = ValidationResult(path=path)

    if not path.exists():
        result.checks.append(Check("file_written", False, "file missing"))
        return result
    result.checks.append(Check("file_written", True))

    result.size_bytes = path.stat().st_size
    result.checks.append(
        Check(
            "file_size",
            result.size_bytes >= MIN_BYTES,
            f"{result.size_bytes} bytes below {MIN_BYTES} floor",
        )
    )

    try:
        reader = PdfReader(str(path))
        pages = [page.extract_text() or "" for page in reader.pages]
    except Exception as exc:  # a corrupt PDF must fail the report, not the run
        result.checks.append(Check("pdf_readable", False, f"{type(exc).__name__}: {exc}"))
        return result
    result.checks.append(Check("pdf_readable", True))

    result.pages = len(pages)
    result.checks.append(
        Check(
            "page_count",
            MIN_PAGES <= result.pages <= MAX_PAGES,
            f"{result.pages} pages outside {MIN_PAGES}-{MAX_PAGES}",
        )
    )

    empty = [i + 1 for i, text in enumerate(pages) if len(text.strip()) < 40]
    result.checks.append(Check("no_blank_pages", not empty, f"pages {empty} are effectively blank"))

    text = _normalize(" ".join(pages))

    expected = {
        "client_name": client.full_name,
        "household": client.household,
        "advisor_name": client.advisor.name,
        "period_label": period.pretty,
        "report_id": report_id,
        "ending_value": f"${metrics.ending_value:,.2f}",
    }
    for name, value in expected.items():
        result.checks.append(
            Check(f"contains_{name}", _normalize(value) in text, f"missing {value!r}")
        )

    for pattern, label in JUNK_PATTERNS:
        match = pattern.search(text)
        result.checks.append(Check(f"no_{label.replace(' ', '_')}", match is None, f"found {label}"))

    holdings_found = sum(1 for holding in metrics.holdings if holding.ticker in text)
    result.checks.append(
        Check(
            "holdings_present",
            holdings_found == len(metrics.holdings),
            f"{holdings_found} of {len(metrics.holdings)} tickers found",
        )
    )

    return result
