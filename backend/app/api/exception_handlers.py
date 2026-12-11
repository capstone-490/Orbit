# Below 50% AI-generated code
from __future__ import annotations

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.domain.exceptions import (
    AuthenticationError,
    AuthorizationDenied,
    AuthorizationServiceUnavailable,
    ConflictError,
    DomainError,
    ExternalIntegrationError,
    HoldExpiredError,
    IntegrationNotConfiguredError,
    InvalidResetTokenError,
    ResourceNotFoundError,
    ValidationDomainError,
)


def register_domain_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def handle_domain_error(_request: Request, exc: DomainError) -> JSONResponse:
        headers: dict[str, str] | None = None
        if isinstance(exc, AuthenticationError):
            status_code = status.HTTP_401_UNAUTHORIZED
            headers = {"WWW-Authenticate": "Bearer"}
        elif isinstance(exc, AuthorizationDenied):
            status_code = status.HTTP_403_FORBIDDEN
        elif isinstance(exc, ResourceNotFoundError):
            status_code = status.HTTP_404_NOT_FOUND
        elif isinstance(exc, ConflictError):
            status_code = status.HTTP_409_CONFLICT
        elif isinstance(exc, HoldExpiredError):
            status_code = status.HTTP_410_GONE
        elif isinstance(exc, ValidationDomainError):
            status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
        elif isinstance(exc, AuthorizationServiceUnavailable):
            status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        elif isinstance(exc, InvalidResetTokenError):
            status_code = status.HTTP_400_BAD_REQUEST
        elif isinstance(exc, ExternalIntegrationError):
            status_code = status.HTTP_502_BAD_GATEWAY
        elif isinstance(
            exc, (AuthorizationServiceUnavailable, IntegrationNotConfiguredError)
        ):
            status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        else:
            status_code = status.HTTP_400_BAD_REQUEST

        return JSONResponse(
            status_code=status_code,
            headers=headers,
            content={
                "error_type": type(exc).__name__,
                "detail": str(exc),
            },
        )
