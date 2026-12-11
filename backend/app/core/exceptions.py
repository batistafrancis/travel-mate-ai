"""Custom domain exceptions and structured HTTP error handlers."""

from fastapi import Request, status
from fastapi.responses import JSONResponse


class GuardrailViolationError(Exception):
    """Raised when user input violates domain rules or security policies."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(message)


async def guardrail_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Return a deterministic HTTP 422 response for guardrail violations."""
    if not isinstance(exc, GuardrailViolationError):
        raise exc

    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "error": {
                "code": exc.message,
                "path": str(request.url.path),
            }
        },
    )
