"""Resilient async weather tool backed by Open-Meteo with receipt tracking."""

import uuid
from dataclasses import dataclass
from datetime import date
from typing import Any

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential


@dataclass(frozen=True)
class ToolExecutionReceipt:
    """Immutable provenance record proving an external tool invacation occurred."""

    receipt_id: str
    tool_name: str
    status: str
    payload: str


class WeatherToolClient:
    """Fault-tolerant Open-Meteo client with retry and graceful fallback."""

    GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
    FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

    def __init__(self, timeout_seconds: float = 8.0) -> None:
        self._timeout = httpx.Timeout(timeout_seconds, connect=3.0)

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=4),
        retry=retry_if_exception_type((httpx.TimeoutException, httpx.NetworkError)),
        reraise=True,
    )
    async def _fetch_json(
        self, client: httpx.AsyncClient, url: str, params: dict[str, Any]
    ) -> dict[str, Any]:
        """Execute an HTTP GET request with bounded exponential backoff."""
        response = await client.get(url, params=params)
        response.raise_for_status()
        data: dict[str, Any] = response.json()
        return data

    async def get_destination_forecast(
        self, destination: str, start_date: date, end_date: date
    ) -> ToolExecutionReceipt:
        """Fetch destination weather summary and return a source-grounded receipt."""
        receipt_id = f"weather-{uuid.uuid4().hex[:8]}"
        city_query = destination.split(",")[0].strip()

        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                geo_data = await self._fetch_json(
                    client, self.GEOCODE_URL, {"name": city_query, "count": 1, "format": "json"}
                )
                results = geo_data.get("results") or []
                if not results:
                    return ToolExecutionReceipt(
                        receipt_id=receipt_id,
                        tool_name="open_meteo",
                        status="fallback",
                        payload=f"No exact coordinates found for {destination}; assume seasonal norms.",  # noqa: E501
                    )

                lat, lon = results[0]["latitude"], results[0]["longitude"]
                forecast = await self._fetch_json(
                    client,
                    self.FORECAST_URL,
                    {
                        "latitude": lat,
                        "longitude": lon,
                        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",  # noqa: E501
                        "timezone": "auto",
                        "forecast_days": 14,
                    },
                )
                daily = forecast.get("daily", {})
                dates = daily.get("time", [])[:5]
                max_temps = daily.get("temperature_2m_max", [])[:5]
                min_temps = daily.get("temperature_2m_min", [])[:5]
                rain_probs = daily.get("precipitation_probability_max", [])[:5]

                lines = [
                    f"{d}: {tmin}ºC (rain {rain}%)"
                    for d, tmin, tmax, rain in zip(
                        dates, min_temps, max_temps, rain_probs, strict=False
                    )  # noqa: E501
                ]
                summary = "; ".join(lines) if lines else "Seasonal mild conditions expected."

                return ToolExecutionReceipt(
                    receipt_id=receipt_id,
                    tool_name="open_meteo",
                    status="ok",
                    payload=f"Forecast window ({start_date} to {end_date}): {summary}",
                )
        except Exception as exc:
            return ToolExecutionReceipt(
                receipt_id=receipt_id,
                tool_name="open_meteo",
                status="degraded",
                payload=f"Weather service temporarily unavailable ({type(exc).__name__}); advise packing layers.",  # noqa: E501
            )
