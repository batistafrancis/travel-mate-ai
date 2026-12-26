"""Defensive Pydantic v2 request and deterministic response schemas."""

import re
from datetime import date
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class CurrencyCode(StrEnum):
    """Supported ISO 4217 currency codes."""

    USD = "USD"
    EUR = "EUR"
    BRL = "BRL"
    GBP = "GBP"


class TravelStyle(StrEnum):
    """Supported travel pacing and accommodation tiers."""

    BUDGET = "budget"
    BALANCED = "balanced"
    CONFORT = "confort"
    ADVENTURE = "adventure"


INJECTION_PATTERNS = re.compile(
    r"("
    r"ignore\s+(all\s+)?previous\s+instructions"
    r"|system\s*prompt"
    r"|^\s*(system|assistant|developer)\s*:"
    r"|<\s*/?\s*(system|untrusted_tool_context|user_request)\s*>"
    r"|jailbreak"
    r")",
    re.IGNORECASE,
)


class TravelPlanRequest(BaseModel):
    """Validated user request for generating a multi-agent travel itinerary."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    origin: str = Field(..., min_length=2, max_length=100, examples=["São Paulo", "Brazil"])
    destination: str = Field(..., min_length=2, max_length=100, examples=["Bariloche", "Argentina"])
    departure_date: date = Field(
        ..., description="Trip start date (must be today or in the future)"
    )
    return_date: date = Field(..., description="Trip end date (must follow departure_date)")
    travelers: int = Field(default=1, ge=1, le=12)
    budget: float = Field(..., gt=50.0, le=50000.0)
    currency: CurrencyCode = Field(default=CurrencyCode.USD)
    travel_style: TravelStyle = Field(default=TravelStyle.BALANCED)
    preferences: list[str] = Field(
        default_factory=list,
        max_length=10,
        examples=[["scenic viewpoints", "local gastronomy", "public transit"]],
    )

    @field_validator("departure_date")
    @classmethod
    def validate_future_departure(cls, value: date) -> date:
        """Prevent historical departure dates prior to execution."""
        if value < date.today():
            raise ValueError("Departure date cannot be in the past.")
        return value

    @field_validator("origin", "destination")
    @classmethod
    def validate_clean_location(cls, value: str) -> str:
        """Reject injection payloads or malformed characters in location fields."""
        if INJECTION_PATTERNS.search(value):
            raise ValueError("Invalid characters or disallowed directive in location field.")
        return value

    @field_validator("preferences")
    @classmethod
    def sanitise_preferences(cls, items: list[str]) -> list[str]:
        """Strip control characters and block prompt injection strings in preferences."""
        cleaned: list[str] = []
        for item in items:
            normalized = re.sub(r"[\x00-\x1f\x7f]", "", item).strip()
            if not normalized:
                continue
            if len(normalized) > 80:
                raise ValueError("Each preference item must not exceed 80 characters.")
            if INJECTION_PATTERNS.search(normalized):
                raise ValueError("Disallowed instruction pattern detected in preferences.")
            cleaned.append(normalized)
        return cleaned

    @model_validator(mode="after")
    def validate_trip_window(self) -> "TravelPlanRequest":
        """Ensure return date follows departure date within allowed duration limits."""
        duration = (self.return_date - self.departure_date).days
        if duration < 1:
            raise ValueError("Return date must be at least one day after departure date.")
        if duration > 30:
            raise ValueError("Trip duration cannot exceed 30 days.")
        return self


class ActivityItem(BaseModel):
    """Single scheduled activity with source grounding metadata."""

    time_slot: str = Field(..., examples=["09:00 - 11:30"])
    title: str
    description: str
    estimated_cost: float = Field(..., ge=0.0)
    source_reference: str = Field(
        default="agent-synthesis",
        description="Identifier linking the recommendation to a tool invocation",
    )


class DayItinerary(BaseModel):
    """Structured daily schedule."""

    day_number: int = Field(..., ge=1)
    calendar_date: date
    weather_summary: str
    activities: list[ActivityItem]


class CostBreakdown(BaseModel):
    """Deterministic budget allocation matrix."""

    currency: CurrencyCode
    accommodation_total: float = Field(..., ge=0.0)
    transport_total: float = Field(..., ge=0.0)
    activities_total: float = Field(..., ge=0.0)
    dining_and_misc_total: float = Field(..., ge=0.0)
    grand_total: float = Field(..., ge=0.0)
    within_budget: bool


class TravelPlanResponse(BaseModel):
    """Deterministic API payload returned to the Flutter client."""

    request_id: str
    destination: str
    total_days: int
    cost_breakdown: CostBreakdown
    daily_itinerary: list[DayItinerary]
    advisories: list[str] = Field(default_factory=list)
