"""Where client data comes from.

Two interchangeable backends behind one protocol:

* `LocalSource` builds the book in-process — used by tests and by anyone who
  wants to run the pipeline without starting a server.
* `HttpSource` talks to the REST API, with the pagination, auth, timeout and
  retry behaviour a real vendor integration needs.

The pipeline only ever sees `PortfolioSource`, so swapping the custodian for a
different API means writing one class, not touching the renderer.
"""

from __future__ import annotations

import asyncio
import random
from typing import Protocol, runtime_checkable

import httpx

from .models import Client

DEFAULT_PAGE_SIZE = 100
RETRY_STATUS = {408, 425, 429, 500, 502, 503, 504}


@runtime_checkable
class PortfolioSource(Protocol):
    async def list_client_ids(self, period: str) -> list[str]: ...

    async def fetch_client(self, client_id: str, period: str) -> Client: ...

    async def aclose(self) -> None: ...


class LocalSource:
    """In-process data, no network. Same payloads the API would return."""

    def __init__(self, count: int | None = None) -> None:
        self.count = count

    def _book(self, period: str) -> tuple[Client, ...]:
        from mock_api.generator import CLIENT_COUNT, build_clients

        return build_clients(period, self.count or CLIENT_COUNT)

    async def list_client_ids(self, period: str) -> list[str]:
        return [client.id for client in self._book(period)]

    async def fetch_client(self, client_id: str, period: str) -> Client:
        for client in self._book(period):
            if client.id == client_id:
                return client
        raise KeyError(f"unknown client {client_id!r}")

    async def aclose(self) -> None:
        return None


class SourceError(RuntimeError):
    pass


class HttpSource:
    """REST client for the portfolio API.

    Retries are deliberately narrow: transport errors and the status codes that
    mean "try again" (429, 5xx). A 404 or a 401 is a data or configuration
    problem, and retrying it just delays the failure by four seconds.
    """

    def __init__(
        self,
        base_url: str,
        api_key: str,
        *,
        timeout: float = 20.0,
        max_attempts: int = 4,
        backoff: float = 0.4,
        concurrency: int = 16,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.max_attempts = max_attempts
        self.backoff = backoff
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            headers={"X-API-Key": api_key, "Accept": "application/json"},
            timeout=timeout,
            limits=httpx.Limits(max_connections=concurrency, max_keepalive_connections=concurrency),
        )

    async def _get(self, path: str, params: dict | None = None) -> dict:
        last_error: Exception | None = None
        for attempt in range(1, self.max_attempts + 1):
            try:
                response = await self._client.get(path, params=params)
                if response.status_code in RETRY_STATUS:
                    raise httpx.HTTPStatusError(
                        f"retryable status {response.status_code}",
                        request=response.request,
                        response=response,
                    )
                response.raise_for_status()
                return response.json()
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code not in RETRY_STATUS:
                    raise SourceError(
                        f"GET {path} failed with {exc.response.status_code}: {exc.response.text[:200]}"
                    ) from exc
                last_error = exc
            except (httpx.TransportError, httpx.HTTPError) as exc:
                last_error = exc

            if attempt < self.max_attempts:
                delay = self.backoff * (2 ** (attempt - 1))
                await asyncio.sleep(delay + random.uniform(0, delay * 0.25))

        raise SourceError(f"GET {path} failed after {self.max_attempts} attempts: {last_error}")

    async def list_client_ids(self, period: str) -> list[str]:
        ids: list[str] = []
        page = 1
        while True:
            payload = await self._get(
                "/v1/clients", {"period": period, "page": page, "page_size": DEFAULT_PAGE_SIZE}
            )
            ids.extend(item["id"] for item in payload["items"])
            if page >= payload["pages"]:
                break
            page += 1
        return ids

    async def fetch_client(self, client_id: str, period: str) -> Client:
        payload = await self._get(f"/v1/clients/{client_id}", {"period": period})
        return Client.model_validate(payload)

    async def aclose(self) -> None:
        await self._client.aclose()


def build_source(kind: str, *, api_url: str, api_key: str, limit: int | None = None) -> PortfolioSource:
    if kind == "local":
        return LocalSource(count=None)
    if kind == "api":
        return HttpSource(api_url, api_key)
    raise ValueError(f"unknown source {kind!r}; expected 'local' or 'api'")
