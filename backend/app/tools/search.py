"""Resilient web search tool with context compaction and fallback mode."""

import asyncio
import uuid
from collections.abc import Sequence
from typing import Any

from tavily import TavilyClient
from tenacity import retry, stop_after_attempt, wait_exponential

from app.core.config import get_settings
from app.tools.weather import ToolExecutionReceipt


class SearchToolClient:
    """Fault-tolerant Tavily search wrapper with automatic local fallback."""

    def __init__(self) -> None:
        settings = get_settings()
        self._api_key = settings.TAVILY_API_KEY.strip()
        self._client = TavilyClient(api_key=self._api_key) if self._api_key else None

    @retry(
        stop=stop_after_attempt(2),
        wait=wait_exponential(multiplier=1, min=1, max=3),
        reraise=True,
    )
    def _execute_sync_search(self, query: str) -> list[dict[str, Any]]:
        """Run a bounded Tavily search query returning concise snippets."""
        if self._client is None:
            raise RuntimeError("Tavily search client is not initialised.")

        response = self._client.search(
            query=query,
            search_depth="basic",
            max_results=4,
            include_answer=True,
        )
        results: list[dict[str, Any]] = response.get("results", [])
        return results

    async def search_travel_options(
        self, destination: str, style: str, preferences: Sequence[str]
    ) -> ToolExecutionReceipt:
        """Retrieve curated attractions and cost estimates with provenance ID."""
        receipt_id = f"search-{uuid.uuid4().hex[:8]}"
        if not self._client:
            return ToolExecutionReceipt(
                receipt_id=receipt_id,
                tool_name="tavily_fallback",
                status="fallback",
                payload=(
                    f"Offline reference for {destination} ({style} tier): "
                    f"Focus on city centre walking tours (~$25), local markets (~$20/day), "
                    f"public transit passes (~$12/day), and user interests: {', '.join(preferences) or 'sightseeing'}."  # noqa: E501
                ),
            )

        pref_str = ", ".join(preferences[:3]) if preferences else "top attractions and dining"
        query = f"{destination} {style} travel guide {pref_str} average prices tickets"

        try:
            raw_results = await asyncio.wait_for(
                asyncio.to_thread(self._execute_sync_search, query),
                timeout=10.0,
            )
            # Context Compaction: strip verbose metadata and cap snippet length
            compacted = []
            for item in raw_results[:4]:
                title = str(item.get("title", ""))[:80]
                snippet = str(item.get("content", "")).replace("\n", " ")[:240]
                compacted.append(f"- {title}: {snippet}")

            payload = (
                "\n".join(compacted)
                if compacted
                else f"General travel highlights for {destination}."
            )  # noqa: E501
            return ToolExecutionReceipt(
                receipt_id=receipt_id,
                tool_name="tavily_search",
                status="ok",
                payload=payload,
            )
        except Exception as exc:
            return ToolExecutionReceipt(
                receipt_id=receipt_id,
                tool_name="tavily_search",
                status="degraded",
                payload=f"Live search degraded ({type(exc).__name__}): using conservative {style} baseline estimates.",  # noqa: E501
            )
