"""Tests verifying LangGraph routing, self-correction retries, and provenance grounding."""

from datetime import date, timedelta
from unittest.mock import AsyncMock

from app.agents.graph import TravelOrchestratorGraph
from app.schemas.travel import CurrencyCode, TravelPlanRequest
from app.tools.weather import ToolExecutionReceipt


class StubPlanningCrew:
    """Deterministic stub simulating an over-budget first draft followed by a valid draft."""

    def __init__(self) -> None:
        self.calls = 0

    def synthesise_itinerary(
        self,
        request: TravelPlanRequest,
        compacted_context: str,
        valid_receipt_ids: list[str],
        validation_feedback: list[str],
    ) -> dict:
        del compacted_context, validation_feedback  # silence unused-parameter warnings
        self.calls += 1
        receipt = valid_receipt_ids[0]
        # First attempt intentionally violates user budget to trigger LangGraph self-correction
        price = 5000.0 if self.calls == 1 else 450.0
        return {
            "cost_breakdown": {
                "currency": request.currency.value,
                "accommodation_total": 200.0,
                "transport_total": 100.0,
                "activities_total": price,
                "dining_and_misc_total": 150.0,
                "grand_total": price + 450.0,
                "within_budget": (price + 450.0) <= request.budget,
            },
            "daily_itinerary": [
                {
                    "day_number": 1,
                    "calendar_date": str(request.departure_date),
                    "weather_summary": "Clear skies, 22°C",
                    "activities": [
                        {
                            "time_slot": "09:00 - 12:00",
                            "title": "Historic Centre Walk",
                            "description": "Guided tour of main landmarks.",
                            "estimated_cost": price,
                            "source_reference": receipt,
                        }
                    ],
                }
            ],
        }


async def test_langgraph_self_corrects_over_budget_draft() -> None:
    """Verify LangGraph detects budget violation and routes back for self-correction."""
    weather_stub = AsyncMock()
    weather_stub.get_destination_forecast.return_value = ToolExecutionReceipt(
        receipt_id="weather-12345678",
        tool_name="open_meteo",
        status="ok",
        payload="Sunny 22°C",
    )

    search_stub = AsyncMock()
    search_stub.search_travel_options.return_value = ToolExecutionReceipt(
        receipt_id="search-87654321",
        tool_name="tavily_search",
        status="ok",
        payload="Historic Centre Walk: $50",
    )

    crew_stub = StubPlanningCrew()
    orchestrator = TravelOrchestratorGraph(
        weather_client=weather_stub,
        search_client=search_stub,
        planning_crew=crew_stub,
    )

    start = date.today() + timedelta(days=2)
    req = TravelPlanRequest(
        origin="São Paulo, Brazil",
        destination="Curitiba, Brazil",
        departure_date=start,
        return_date=start + timedelta(days=2),
        budget=1200.0,
        currency=CurrencyCode.USD,
    )

    response, trace = await orchestrator.run(req)

    assert crew_stub.calls == 2, (
        f"Unexpected calls={crew_stub.calls}, trace={trace}, advisories={response.advisories}"
    )
    assert response.cost_breakdown.within_budget is True
    assert "verify_guardrails:retry_1" in trace
    assert "verify_guardrails:passed" in trace
