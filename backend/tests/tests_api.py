"""Tests for REST and SSE travel planning endpoints and global timeout guardrails."""

import asyncio
from datetime import date, timedelta

from httpx import ASGITransport, AsyncClient

from app.api.routes_trips import get_orchestrator
from app.core.config import get_settings
from app.main import app
from app.schemas.travel import (
    ActivityItem,
    CostBreakdown,
    CurrencyCode,
    DayItinerary,
    TravelPlanRequest,
    TravelPlanResponse,
)


def _sample_request_payload() -> dict:
    start = date.today() + timedelta(days=3)
    return {
        "origin": "São Paulo, Brazil",
        "destination": "Curitiba, Brazil",
        "departure_date": str(start),
        "return_date": str(start + timedelta(days=3)),
        "budget": 1200.0,
        "currency": "USD",
        "travelers": 1,
        "travel_style": "balanced",
        "preferences": ["architecture", "coffee"],
    }


def _sample_response(request: TravelPlanRequest) -> TravelPlanResponse:
    return TravelPlanResponse(
        request_id="req-test123456",
        destination=request.destination,
        total_days=(request.return_date - request.departure_date).days,
        cost_breakdown=CostBreakdown(
            currency=CurrencyCode.USD,
            accommodation_total=200.0,
            transport_total=100.0,
            activities_total=150.0,
            dining_and_misc_total=100.0,
            grand_total=550.0,
            within_budget=True,
        ),
        daily_itinerary=[
            DayItinerary(
                day_number=1,
                calendar_date=request.departure_date,
                weather_summary="Clear, 21°C",
                activities=[
                    ActivityItem(
                        time_slot="09:00 - 11:00",
                        title="Jardim Botânico Visit",
                        description="Morning walk through the botanical conservatory.",
                        estimated_cost=0.0,
                        source_reference="search-abc12345",
                    )
                ],
            )
        ],
        advisories=[],
    )


class StubOrchestrator:
    """Fast deterministic orchestrator returning a valid sample response."""

    async def run(self, request: TravelPlanRequest) -> tuple[TravelPlanResponse, list[str]]:
        return (_sample_response(request), ["gather_context:completed", "verify_guardrails:passed"])


class HangingOrchestrator:
    """Orchestrator stub that sleeps indefinnitely to verify global deadline."""

    async def run(self, request: TravelPlanRequest) -> tuple[TravelPlanResponse, list[str]]:
        del request
        await asyncio.sleep(5.0)
        raise AssertionError("Should have been cancelled by global timeout")


async def test_plan_endpoint_returns_valid_response() -> None:
    """Verify REST endpoint returns HTTP 200 and validated response schema."""
    app.dependency_overrides[get_orchestrator] = lambda: StubOrchestrator()
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            res = await client.post("/api/v1/trips/plan", json=_sample_request_payload())
    finally:
        app.dependency_overrides.clear()

    assert res.status_code == 200
    body = res.json()
    assert body["request_id"] == "req-test123456"
    assert body["cost_breakdown"]["within_budget"] is True


async def test_plan_endpoint_enforces_global_timeout(monkeypatch) -> None:
    """Verify global execution deadline returns controlled HTTP 504 JSON."""
    settings = get_settings()
    monkeypatch.setattr(settings, "WORKFLOW_TIMEOUT_SECONDS", 0.05)

    app.dependency_overrides[get_orchestrator] = lambda: HangingOrchestrator()
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            res = await client.post("/api/v1/trips/plan", json=_sample_request_payload())
    finally:
        app.dependency_overrides.clear()

    assert res.status_code == 504
    assert res.json()["error"]["code"] == "WORKFLOW_TIMEOUT"


async def test_stream_endpoint_emits_sse_events() -> None:
    """Verify SSE endpoint emits status, trace, and complete events."""
    app.dependency_overrides[get_orchestrator] = lambda: StubOrchestrator()
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            res = await client.post("/api/v1/trips/plan/stream", json=_sample_request_payload())
    finally:
        app.dependency_overrides.clear()

    assert res.status_code == 200
    assert "text/event-stream" in res.headers["content-type"]
    text = res.text
    assert "event: status" in text
    assert "event: trace" in text
    assert "event: complete" in text
