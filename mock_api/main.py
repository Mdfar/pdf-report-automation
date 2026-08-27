"""Mock portfolio API.

Stands in for the custodial system the pipeline would read from in a real
engagement. It is deliberately unhelpful in the ways real APIs are: it requires
an API key, paginates the client list, adds latency, and can be told to fail a
percentage of requests so the retry path in `reportgen.sources` is exercised
against something other than a happy path.

    uvicorn mock_api.main:app --port 8000
    curl -H "X-API-Key: demo-key" "http://localhost:8000/v1/clients?period=2026-Q2"
"""

from __future__ import annotations

import asyncio
import os
import random

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import JSONResponse

from reportgen.models import ReportPeriod

from .generator import CLIENT_COUNT, build_clients

API_KEY = os.getenv("PORTFOLIO_API_KEY", "demo-key")
LATENCY_MS = int(os.getenv("PORTFOLIO_API_LATENCY_MS", "20"))
FLAKY_RATE = float(os.getenv("PORTFOLIO_API_FLAKY_RATE", "0"))

app = FastAPI(
    title="Meridian Portfolio API (mock)",
    version="1.0.0",
    description="Synthetic portfolio data for the PDF report generation pipeline.",
)


def _authorize(api_key: str | None) -> None:
    if api_key != API_KEY:
        raise HTTPException(status_code=401, detail="invalid or missing X-API-Key")


async def _simulate_conditions() -> None:
    if LATENCY_MS:
        await asyncio.sleep(random.uniform(LATENCY_MS * 0.5, LATENCY_MS * 1.5) / 1000)
    if FLAKY_RATE and random.random() < FLAKY_RATE:
        raise HTTPException(status_code=503, detail="upstream temporarily unavailable")


def _validate_period(period: str) -> ReportPeriod:
    try:
        return ReportPeriod.from_label(period)
    except (ValueError, KeyError) as exc:
        raise HTTPException(status_code=422, detail=f"invalid period {period!r}") from exc


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "clients": CLIENT_COUNT}


@app.get("/v1/clients")
async def list_clients(
    period: str = Query(..., examples=["2026-Q2"]),
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=500),
    x_api_key: str | None = Header(None, alias="X-API-Key"),
) -> JSONResponse:
    _authorize(x_api_key)
    await _simulate_conditions()
    _validate_period(period)

    book = build_clients(period)
    total = len(book)
    pages = max(1, -(-total // page_size))
    window = book[(page - 1) * page_size : page * page_size]

    return JSONResponse(
        {
            "period": period,
            "page": page,
            "pages": pages,
            "page_size": page_size,
            "total": total,
            "items": [
                {
                    "id": client.id,
                    "household": client.household,
                    "full_name": client.full_name,
                    "advisor": client.advisor.name,
                    "market_value": client.market_value,
                }
                for client in window
            ],
        }
    )


@app.get("/v1/clients/{client_id}")
async def get_client(
    client_id: str,
    period: str = Query(..., examples=["2026-Q2"]),
    x_api_key: str | None = Header(None, alias="X-API-Key"),
) -> JSONResponse:
    _authorize(x_api_key)
    await _simulate_conditions()
    _validate_period(period)

    for client in build_clients(period):
        if client.id == client_id:
            return JSONResponse(client.model_dump(mode="json"))
    raise HTTPException(status_code=404, detail=f"client {client_id} not found")
