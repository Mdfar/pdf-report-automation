"""End-to-end tests: real Chromium, real PDFs, real validation.

Slower than the rest of the suite (a browser has to start), so they are marked
`slow` and can be skipped with `-m "not slow"` during a tight edit loop.

The corruption tests matter most: they prove the validator actually catches a
broken report rather than rubber-stamping whatever the renderer produced.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from pypdf import PdfReader

from mock_api.generator import build_clients
from reportgen.metrics import compute
from reportgen.models import ReportPeriod
from reportgen.pipeline import BatchConfig, run_batch
from reportgen.render import ReportRenderer, report_id
from reportgen.sources import LocalSource
from reportgen.validate import validate_pdf

pytestmark = pytest.mark.slow

PERIOD = ReportPeriod.from_label("2026-Q2")


@pytest.fixture(scope="module")
def batch(tmp_path_factory) -> tuple[Path, object]:
    out = tmp_path_factory.mktemp("batch")
    config = BatchConfig(period="2026-Q2", output_dir=out, concurrency=2, limit=4, keep_html=True)
    result = asyncio.run(run_batch(LocalSource(), config))
    return out, result


def test_batch_writes_one_valid_pdf_per_client(batch):
    out, result = batch
    assert len(result.outcomes) == 4
    assert result.failed == [], [o.failures for o in result.failed]
    assert len(list(out.glob("*.pdf"))) == 4


def test_batch_records_timings_and_page_counts(batch):
    _, result = batch
    for outcome in result.outcomes:
        assert outcome.pages >= 4
        assert outcome.size_bytes > 30_000
        assert outcome.total_ms > 0
        assert outcome.attempts == 1


def test_pdf_carries_running_headers_and_page_numbers(batch):
    out, result = batch
    outcome = result.outcomes[0]
    reader = PdfReader(str(outcome.path))
    last_page = reader.pages[-1].extract_text()
    assert f"Page {len(reader.pages)} of {len(reader.pages)}" in " ".join(last_page.split())
    assert outcome.household in " ".join(last_page.split())


def test_pdf_text_layer_is_searchable(batch):
    """A scanned-looking PDF with no text layer would fail every downstream use."""
    out, result = batch
    reader = PdfReader(str(result.outcomes[0].path))
    text = " ".join(page.extract_text() or "" for page in reader.pages)
    assert len(text) > 3_000
    assert "Quarterly Portfolio Review" in text


def test_manifest_columns_survive_a_round_trip(batch, tmp_path):
    from reportgen.manifest import write_manifest

    _, result = batch
    path = write_manifest(result, tmp_path / "manifest.csv")
    rows = path.read_text(encoding="utf-8").splitlines()
    assert len(rows) == len(result.outcomes) + 1
    assert rows[0].startswith("client_id,client_name,household")


# --- validator behaviour -------------------------------------------------


def _render_one(tmp_path: Path, client_index: int = 0):
    client = build_clients("2026-Q2", 3)[client_index]
    config = BatchConfig(period="2026-Q2", output_dir=tmp_path, concurrency=1, only=[client.id])
    result = asyncio.run(run_batch(LocalSource(), config))
    return client, result.outcomes[0]


def test_validator_passes_a_good_report(tmp_path):
    client, outcome = _render_one(tmp_path)
    metrics = compute(client, PERIOD)
    result = validate_pdf(outcome.path, client, PERIOD, metrics, report_id(client, PERIOD))
    assert result.ok, result.failure_summary
    assert result.pages >= 4


def test_validator_rejects_a_report_for_the_wrong_client(tmp_path):
    """The classic mail-merge failure: right template, wrong recipient."""
    client, outcome = _render_one(tmp_path)
    other = build_clients("2026-Q2", 3)[1]
    result = validate_pdf(outcome.path, other, PERIOD, compute(other, PERIOD), report_id(other, PERIOD))
    assert not result.ok
    assert any("contains_client_name" in check.name for check in result.failures)


def test_validator_rejects_a_truncated_file(tmp_path):
    client, outcome = _render_one(tmp_path)
    broken = tmp_path / "broken.pdf"
    broken.write_bytes(outcome.path.read_bytes()[:5_000])
    result = validate_pdf(broken, client, PERIOD, compute(client, PERIOD), report_id(client, PERIOD))
    assert not result.ok
    assert {"file_size", "pdf_readable"} & {check.name for check in result.failures}


def test_validator_rejects_a_missing_file(tmp_path):
    client = build_clients("2026-Q2", 1)[0]
    result = validate_pdf(
        tmp_path / "nope.pdf", client, PERIOD, compute(client, PERIOD), report_id(client, PERIOD)
    )
    assert not result.ok
    assert result.failures[0].name == "file_written"


def test_validator_catches_unrendered_template_markup(tmp_path):
    """Simulates a template regression that ships `{{ client.name }}` to a client."""
    client = build_clients("2026-Q2", 1)[0]
    metrics = compute(client, PERIOD)
    renderer = ReportRenderer()
    html, _ = renderer.render(client, PERIOD)
    # Corrupt a visible element, not the <title>: the document title never
    # reaches the PDF text layer, so a check against it would prove nothing.
    html = html.replace(client.full_name, "{{ client.full_name }}", 1)

    async def _render() -> Path:
        from reportgen.pdf import PdfEngine

        destination = tmp_path / "corrupt.pdf"
        async with PdfEngine(concurrency=1, browsers=1) as engine:
            await engine.render(
                html,
                destination,
                firm="Meridian Wealth Partners",
                household=client.household,
                period=PERIOD.pretty,
                report_id=report_id(client, PERIOD),
            )
        return destination

    path = asyncio.run(_render())
    result = validate_pdf(path, client, PERIOD, metrics, report_id(client, PERIOD))
    assert not result.ok
    assert any("template_markup" in check.name for check in result.failures)


def test_batch_reports_one_bad_client_without_failing_the_run(tmp_path):
    """A single unusable record must not take the other reports down with it."""

    class OneBadRecord(LocalSource):
        async def fetch_client(self, client_id: str, period: str):
            if client_id == "CLI-0002":
                raise ValueError("payload rejected by upstream")
            return await super().fetch_client(client_id, period)

    config = BatchConfig(
        period="2026-Q2", output_dir=tmp_path, concurrency=2, limit=3, max_attempts=1
    )
    result = asyncio.run(run_batch(OneBadRecord(), config))

    assert len(result.succeeded) == 2
    assert len(result.failed) == 1
    assert result.failed[0].client_id == "CLI-0002"
    assert "payload rejected" in result.failed[0].failures
