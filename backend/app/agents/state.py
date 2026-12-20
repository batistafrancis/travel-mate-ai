"""Typed LangGraph state schema for governed multi-agent memory."""

from typing import Any, Required, TypedDict

from app.schemas.travel import TravelPlanRequest, TravelPlanResponse


class AgentWorkflowState(TypedDict, total=False):
    """Controlled state bus shared across LangGraph nodes."""

    request_id: Required[str]
    request: Required[TravelPlanRequest]
    raw_receipts: list[dict[str, str]]
    compacted_context: str
    valid_receipt_ids: list[str]
    draft_plan: dict[str, Any]
    validation_errors: list[str]
    retry_count: int
    advisories: list[str]
    final_response: TravelPlanResponse
    trace_events: list[str]
