"""Lightweight structured telemetry and execution-span logging for Cloud Run."""

import json
import logging
import time
from collections.abc import Generator
from contextlib import contextmanager
from typing import Any

logger = logging.getLogger("travel_mate.telemetry")


def emit_structured_event(event_name: str, attributes: dict[str, Any]) -> None:
    """Emit a single-line JSON log record compatible with Cloud Logging."""
    record = {"event": event_name, **attributes}
    logger.info(json.dumps(record, default=str))


@contextmanager
def trace_span(
    span_name: str,
    attributes: dict[str, Any] | None = None,
) -> Generator[dict[str, Any], None, None]:
    """Measure wall-clock latency for a workflow stage or external tool call."""
    span_attrs: dict[str, Any] = dict(attributes or {})
    start = time.perf_counter()
    status = "ok"
    try:
        yield span_attrs
    except Exception as exc:
        status = "error"
        span_attrs["error_type"] = type(exc).__name__
        raise
    finally:
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
        emit_structured_event(
            "span_completed",
            {
                "span": span_name,
                "status": status,
                "latency_ms": elapsed_ms,
                **span_attrs,
            },
        )
