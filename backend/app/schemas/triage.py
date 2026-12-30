"""Probabilistic output triage schema inspired by TypeSafe AI's Jev pattern."""

from pydantic import BaseModel, Field


class ItineraryConfidenceGate(BaseModel):
    """Confidence probabilities on key itinerary quality and safety dimensions."""

    budget_reliability: float = Field(
        ge=0.0,
        le=1.0,
        description="Probability that all estimated costs reflect realistic local prices.",
    )
    grounding_confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="Probability that every activity is supported by retrieved tool receipts.",
    )
    safety_risk: float = Field(
        ge=0.0,
        le=1.0,
        description="Probability that the itinerary includes an unsafe or restricted advisory.",
    )

    def requires_review(
        self,
        *,
        min_budget_confidence: float = 0.75,
        min_grounding_confidence: float = 0.80,
        max_safety_risk: float = 0.15,
    ) -> bool:
        """Apply deterministic threshold rules to decide whether to trigger review/retry."""
        return (
            self.budget_reliability < min_budget_confidence
            or self.grounding_confidence < min_grounding_confidence
            or self.safety_risk > max_safety_risk
        )
