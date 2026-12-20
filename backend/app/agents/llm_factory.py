"""Centralised Vertex AI / Gemini model factory."""

from langchain_google_vertexai import ChatVertexAI

from app.core.config import get_settings


def build_gemini_llm(temperature: float = 0.1) -> ChatVertexAI:
    """Instantiate a configured Vertex AI Gemini chat model."""
    settings = get_settings()
    return ChatVertexAI(
        model_name=settings.GEMINI_MODEL_NAME,
        project=settings.GCP_PROJECT_ID,
        location=settings.GCP_LOCATION,
        temperature=temperature,
        max_retries=2,
    )
