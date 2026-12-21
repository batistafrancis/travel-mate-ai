"""REST and Server-Sent Events (SSE) endpoints for travel itinerary planning."""

import asyncio
import json
from collections.abc import AsyncGenerator
from typing import Protocol

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sse_starlette.sse import EventSourceResponse

from app.agents.graph import TravelOrchestratorGraph
from app.core.config import get_settings
from app.schemas.travel import TravelPlanRequest, TravelPlanResponse

router = APIRouter(prefix="/api/v1/trips", tags=["trips"])


class OrchestratorProtocol(Protocol):
    """Structural interface for travel orchestration execution."""

    async def run(self, request: TravelPlanRequest) -> tuple[TravelPlanResponse, list[str]]:
        """Execute the multi-agent workflow and return response plus trace events."""
        ...


def get_orchestrator() -> OrchestratorProtocol:
    """Provide the default LangGraph orchestrator instance."""
    return TravelOrchestratorGraph()


@router.post(
    "/plan",
    response_model=TravelPlanResponse,
    status_code=status.HTTP_200_OK,
    summary="Generate a verified travel itinerary (REST)",
)
async def create_travel_plan(
    payload: TravelPlanRequest,
    orchestrator: OrchestratorProtocol = Depends(get_orchestrator),  # noqa: B008
) -> TravelPlanResponse | JSONResponse:
    """Execute the multi-agent workflow under a global wall-clock deadline."""
    settings = get_settings()
    timeout_seconds = settings.WORKFLOW_TIMEOUT_SECONDS

    try:
        response, _trace = await asyncio.wait_for(
            orchestrator.run(payload),
            timeout=timeout_seconds,
        )
        return response
    except TimeoutError:
        return JSONResponse(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            content={
                "error": {
                    "code": "WORKFLOW_TIMEOUT",
                    "message": (
                        f"Itinerary generation exceeded the {timeout_seconds}s "
                        "execution deadline. Please retry or narrow your trip scope."
                    ),
                }
            },
        )


@router.post(
    "/plan/stream",
    summary="Generate a travel itinerary with real-time SSE progress updates",
)
async def stream_travel_plan(
    payload: TravelPlanRequest,
    orchestrator: OrchestratorProtocol = Depends(get_orchestrator),  # noqa: B008
) -> EventSourceResponse:
    """Stream workflow milestones and final itinerary payload via Server-Sent Events."""
    settings = get_settings()
    timeout_seconds = settings.WORKFLOW_TIMEOUT_SECONDS

    async def event_generator() -> AsyncGenerator[dict[str, str], None]:
        yield {
            "event": "status",
            "data": json.dumps(
                {"stage": "accepted", "message": f"Planning trip to {payload.destination}..."},
            ),
        }

        try:
            response, trace = await asyncio.wait_for(
                orchestrator.run(payload),
                timeout=timeout_seconds,
            )
            for trace_event in trace:
                yield {
                    "event": "trace",
                    "data": json.dumps({"event": trace_event}),
                }

            yield {
                "event": "complete",
                "data": response.model_dump_json(),
            }
        except TimeoutError:
            yield {
                "event": "error",
                "data": json.dumps(
                    {
                        "code": "WORKFLOW_TIMEOUT",
                        "message": {
                            f"Itinerary generation exceeded the {timeout_seconds}s "
                            "execution deadline."
                        },
                    }
                ),
            }

    return EventSourceResponse(event_generator())
