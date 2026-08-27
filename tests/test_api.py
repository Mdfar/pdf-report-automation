"""Mock API and HTTP source tests.

Covers the integration behaviour that breaks in production: auth, pagination,
retry on transient failure, and no retry on a permanent one.
"""

from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient

from mock_api.main import app
from reportgen.models import Client
from reportgen.sources import HttpSource, LocalSource, SourceError, build_source

HEADERS = {"X-API-Key": "demo-key"}


@pytest.fixture(scope="module")
def api() -> TestClient:
    return TestClient(app)


def test_health(api):
    assert api.get("/health").json()["status"] == "ok"


def test_missing_api_key_is_rejected(api):
    assert api.get("/v1/clients", params={"period": "2026-Q2"}).status_code == 401


def test_bad_period_is_rejected(api):
    response = api.get("/v1/clients", params={"period": "2026-Q9"}, headers=HEADERS)
    assert response.status_code == 422


def test_client_list_paginates(api):
    first = api.get(
        "/v1/clients", params={"period": "2026-Q2", "page": 1, "page_size": 50}, headers=HEADERS
    ).json()
    assert first["total"] == 220
    assert first["pages"] == 5
    assert len(first["items"]) == 50

    last = api.get(
        "/v1/clients", params={"period": "2026-Q2", "page": 5, "page_size": 50}, headers=HEADERS
    ).json()
    assert len(last["items"]) == 20
    assert first["items"][0]["id"] != last["items"][0]["id"]


def test_client_detail_parses_into_the_domain_model(api):
    payload = api.get("/v1/clients/CLI-0003", params={"period": "2026-Q2"}, headers=HEADERS).json()
    client = Client.model_validate(payload)
    assert client.id == "CLI-0003"
    assert client.accounts and client.valuations
    assert client.market_value > 0


def test_unknown_client_is_a_404(api):
    response = api.get("/v1/clients/CLI-9999", params={"period": "2026-Q2"}, headers=HEADERS)
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_http_source_retries_transient_failures():
    """Two 503s then a 200: the source should keep going and return the data."""
    attempts = {"count": 0}
    good = LocalSource(count=3)
    client = await good.fetch_client("CLI-0001", "2026-Q2")

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] < 3:
            return httpx.Response(503, json={"detail": "unavailable"})
        return httpx.Response(200, json=client.model_dump(mode="json"))

    source = HttpSource("http://test", "demo-key", backoff=0.01)
    source._client = httpx.AsyncClient(
        base_url="http://test", transport=httpx.MockTransport(handler)
    )
    fetched = await source.fetch_client("CLI-0001", "2026-Q2")
    await source.aclose()

    assert attempts["count"] == 3
    assert fetched.id == "CLI-0001"


@pytest.mark.asyncio
async def test_http_source_does_not_retry_a_404():
    """Retrying a permanent error just delays the failure."""
    attempts = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        return httpx.Response(404, json={"detail": "not found"})

    source = HttpSource("http://test", "demo-key", backoff=0.01)
    source._client = httpx.AsyncClient(
        base_url="http://test", transport=httpx.MockTransport(handler)
    )
    with pytest.raises(SourceError):
        await source.fetch_client("CLI-9999", "2026-Q2")
    await source.aclose()

    assert attempts["count"] == 1


@pytest.mark.asyncio
async def test_http_source_gives_up_after_max_attempts():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503)

    source = HttpSource("http://test", "demo-key", max_attempts=3, backoff=0.01)
    source._client = httpx.AsyncClient(
        base_url="http://test", transport=httpx.MockTransport(handler)
    )
    with pytest.raises(SourceError, match="after 3 attempts"):
        await source.fetch_client("CLI-0001", "2026-Q2")
    await source.aclose()


@pytest.mark.asyncio
async def test_local_source_lists_and_fetches():
    source = LocalSource(count=5)
    ids = await source.list_client_ids("2026-Q2")
    assert len(ids) == 5
    client = await source.fetch_client(ids[0], "2026-Q2")
    assert client.id == ids[0]
    with pytest.raises(KeyError):
        await source.fetch_client("CLI-9999", "2026-Q2")


def test_build_source_rejects_an_unknown_backend():
    with pytest.raises(ValueError):
        build_source("ftp", api_url="http://x", api_key="k")
