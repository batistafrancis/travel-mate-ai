"""LangGraph state-machine orchestrator with bounded self-correction."""

import asyncio
import uuid
from datetime import timedelta
from typing import Any, Protocol

from langgraph.graph import END, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.agents.crew import TravelPlanningCrew
from app.agents.state import AgentWorkflowState
from app.schemas.travel import (
    ActivityItem,
    CostBreakdown,
    DayItinerary,
    TravelPlanRequest,
    TravelPlanResponse,
)
from app.tools.search import SearchToolClient
from app.tools.weather import WeatherToolClient


# Structural interface so Pylance accepts StubPlanningCrew in tests
class PlanningCrewProtocol(Protocol):
    """Structural interface for itinerary synthesis crews."""

    def synthesise_itinerary(
        self,
        request: TravelPlanRequest,
        compacted_context: str,
        valid_receipt_ids: list[str],
        validation_feedback: list[str],
    ) -> dict[str, Any]:
        """Generate a raw itinerary dictionary matching TravelPlanResponse."""
        ...


class TravelOrchestratorGraph:
    """Production LangGraph state machine governing tool execution and agent synthesis."""

    MAX_SELF_CORRECTION_RETRIES = 2

    def __init__(
        self,
        weather_client: WeatherToolClient | None = None,
        search_client: SearchToolClient | None = None,
        planning_crew: PlanningCrewProtocol | None = None,
    ) -> None:
        self._weather = weather_client or WeatherToolClient()
        self._search = search_client or SearchToolClient()
        self._crew = planning_crew or TravelPlanningCrew()
        self._graph = self._compile_graph()

    async def _gather_context_node(self, state: AgentWorkflowState) -> dict[str, Any]:
        """Invoke weather and search tools concurrently with fault tolerance."""
        req = state["request"]
        weather_receipt, search_receipt = await asyncio.gather(
            self._weather.get_destination_forecast(
                req.destination, req.departure_date, req.return_date
            ),
            self._search.search_travel_options(
                req.destination, req.travel_style.value, req.preferences
            ),
        )

        advisories: list[str] = []
        for receipt in (weather_receipt, search_receipt):
            if receipt.status != "ok":
                advisories.append(f"[{receipt.tool_name}] {receipt.payload}")

        return {
            "raw_receipts": [
                {
                    "receipt_id": weather_receipt.receipt_id,
                    "tool_name": weather_receipt.tool_name,
                    "payload": weather_receipt.payload,
                },
                {
                    "receipt_id": search_receipt.receipt_id,
                    "tool_name": search_receipt.tool_name,
                    "payload": search_receipt.payload,
                },
            ],
            "advisories": advisories,
            "trace_events": state.get("trace_events", []) + ["gather_context:completed"],
        }

    def _compact_context_node(self, state: AgentWorkflowState) -> dict[str, Any]:
        """Distil tool receipts into bounded, source-attributed state context."""
        receipts = state.get("raw_receipts", [])
        valid_ids = [r["receipt_id"] for r in receipts]
        distilled_lines = [
            f"[receipt:{r['receipt_id']}] ({r['tool_name']}): {r['payload'][:400]}"
            for r in receipts
        ]
        return {
            "compacted_context": "\n".join(distilled_lines),
            "valid_receipt_ids": valid_ids,
            "trace_events": state.get("trace_events", []) + ["compact_context:completed"],
        }

    async def _plan_itinerary_node(self, state: AgentWorkflowState) -> dict[str, Any]:
        """Delegate synthesis and budget optimisation to the CrewAI specialist team."""
        req = state["request"]
        attempt = state.get("retry_count", 0)
        try:
            draft = await asyncio.to_thread(
                self._crew.synthesise_itinerary,
                req,
                state.get("compacted_context", ""),
                state.get("valid_receipt_ids", []),
                state.get("validation_errors", []),
            )
            return {
                "draft_plan": draft,
                "validation_errors": [],
                "trace_events": state.get("trace_events", [])
                + [f"plan_itinerary:attempt_{attempt + 1}"],  # noqa: E501
            }
        except Exception as exc:
            return {
                "draft_plan": {},
                "validation_errors": [f"Agent JSON synthesis failed: {exc}"],
                "retry_count": attempt + 1,
                "trace_events": state.get("trace_events", []) + ["plan_itinerary:parse_error"],
            }

    def _verify_guardrails_node(self, state: AgentWorkflowState) -> dict[str, Any]:
        """Run deterministic post-checks on budget arithmetic, schema, and provenance."""
        req = state["request"]
        draft = state.get("draft_plan") or {}
        valid_ids = set(state.get("valid_receipt_ids", []))
        errors: list[str] = list(state.get("validation_errors", []))

        if not errors:
            try:
                cost = CostBreakdown(**draft.get("cost_breakdown", {}))
                if cost.grand_total > req.budget:
                    errors.append(
                        f"Grand total {cost.grand_total} exceeds user budget {req.budget}."
                    )

                days_raw = draft.get("daily_itinerary", [])
                if not days_raw:
                    errors.append("Generated itinerary contains zero days.")

                parsed_days: list[DayItinerary] = []
                for _idx, day_obj in enumerate(days_raw):
                    day_item = DayItinerary(**day_obj)
                    for act in day_item.activities:
                        if valid_ids and act.source_reference not in valid_ids:
                            errors.append(
                                f"Ungrounded activity '{act.title}' cited unknown source '{act.source_reference}'."  # noqa: E501
                            )
                    parsed_days.append(day_item)

                if not errors:
                    response = TravelPlanResponse(
                        request_id=state["request_id"],
                        destination=req.destination,
                        total_days=(req.return_date - req.departure_date).days,
                        cost_breakdown=cost,
                        daily_itinerary=parsed_days,
                        advisories=state.get("advisories", []),
                    )
                    return {
                        "final_response": response,
                        "validation_errors": [],
                        "trace_events": state.get("trace_events", [])
                        + ["verify_guardrails:passed"],
                    }
            except Exception as exc:
                errors.append(f"Schema verification failed: {exc}")

        next_retry = state.get("retry_count", 0) + 1
        if next_retry > self.MAX_SELF_CORRECTION_RETRIES:
            fallback = self._build_deterministic_fallback(state, errors)
            return {
                "final_response": fallback,
                "validation_errors": errors,
                "retry_count": next_retry,
                "trace_events": state.get("trace_events", []) + ["verify_guardrails:fallback_used"],
            }

        return {
            "validation_errors": errors,
            "retry_count": next_retry,
            "trace_events": state.get("trace_events", [])
            + [f"verify_guardrails:retry_{next_retry}"],
        }

    def _route_after_verification(self, state: AgentWorkflowState) -> str:
        """Route either to END on verified output/fallback or back to planner for self-correction."""  # noqa: E501
        if "final_response" in state and state["final_response"] is not None:
            return END
        return "plan_itinerary"

    def _build_deterministic_fallback(
        self, state: AgentWorkflowState, errors: list[str]
    ) -> TravelPlanResponse:
        """Construct a guaranteed budget-safe fallback plan if self-correction caps out."""
        req = state["request"]
        duration = (req.return_date - req.departure_date).days
        receipt_id = (state.get("valid_receipt_ids") or ["system-fallback"])[0]
        daily_allowance = round((req.budget * 0.85) / max(duration, 1), 2)

        days = [
            DayItinerary(
                day_number=i + 1,
                calendar_date=req.departure_date + timedelta(days=i),
                weather_summary="Check local forecast prior to departure",
                activities=[
                    ActivityItem(
                        time_slot="10:00 - 16:00",
                        title=f"{req.destination} Curated Local Exploration",
                        description="Self-guided cultural walk and local dining within budget cap.",
                        estimated_cost=daily_allowance,
                        source_reference=receipt_id,
                    )
                ],
            )
            for i in range(duration)
        ]

        total_act = round(daily_allowance * duration, 2)
        cost = CostBreakdown(
            currency=req.currency,
            accommodation_total=0.0,
            transport_total=0.0,
            activities_total=total_act,
            dining_and_misc_total=0.0,
            grand_total=total_act,
            within_budget=True,
        )
        advisories = list(state.get("advisories", []))
        advisories.append(
            f"Deterministic budget-safe fallback activated after validation retries ({'; '.join(errors[:2])})."  # noqa: E501
        )
        return TravelPlanResponse(
            request_id=state["request_id"],
            destination=req.destination,
            total_days=duration,
            cost_breakdown=cost,
            daily_itinerary=days,
            advisories=advisories,
        )

    def _compile_graph(self) -> CompiledStateGraph:
        """Build and compile the bounded LangGraph workflow."""
        workflow = StateGraph(AgentWorkflowState)
        workflow.add_node("gather_context", self._gather_context_node)
        workflow.add_node("compact_context", self._compact_context_node)
        workflow.add_node("plan_itinerary", self._plan_itinerary_node)
        workflow.add_node("verify_guardrails", self._verify_guardrails_node)

        workflow.set_entry_point("gather_context")
        workflow.add_edge("gather_context", "compact_context")
        workflow.add_edge("compact_context", "plan_itinerary")
        workflow.add_edge("plan_itinerary", "verify_guardrails")
        workflow.add_conditional_edges(
            "verify_guardrails",
            self._route_after_verification,
            {
                "plan_itinerary": "plan_itinerary",
                END: END,
            },
        )
        return workflow.compile()

    async def run(self, request: TravelPlanRequest) -> tuple[TravelPlanResponse, list[str]]:
        """Execute the workflow under a strict recursion limit and return response + trace."""
        initial_state: AgentWorkflowState = {
            "request_id": f"req-{uuid.uuid4().hex[:10]}",
            "request": request,
            "retry_count": 0,
            "validation_errors": [],
            "trace_events": [],
        }
        final_state = await self._graph.ainvoke(
            initial_state,
            config={"recursion_limit": 12},
        )
        return final_state["final_response"], final_state.get("trace_events", [])
