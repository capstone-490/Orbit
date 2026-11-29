# No substantial AI-generated code
from __future__ import annotations

from datetime import UTC, datetime

from fastapi import Depends, Request

from app.domain.authorization import AbstractAuthorizer, PrimaryAdvisorAuthorizer
from app.domain.uow import AbstractUnitOfWork
from app.infrastructure.uow import SqlAlchemyUnitOfWork
from app.services.advisors import AdvisorService
from app.services.auth import AuthService
from app.services.clients import ClientService
from app.services.public_booking import PublicBookingService


def get_clock() -> datetime:
    return datetime.now(tz=UTC)


def get_uow(request: Request) -> AbstractUnitOfWork:
    session_factory = getattr(request.app.state, "session_factory", None)
    if session_factory is None:
        raise RuntimeError(
            "app.state.session_factory is not initialized. "
            "Ensure FastAPI lifespan is active or override 'get_uow' in tests."
        )
    return SqlAlchemyUnitOfWork(session_factory)


def get_authorizer() -> AbstractAuthorizer:
    """Swap to OpenFGAAuthorizer here once OpenFGA is enabled."""
    return PrimaryAdvisorAuthorizer()


def get_auth_service(uow: AbstractUnitOfWork = Depends(get_uow)) -> AuthService:
    return AuthService(uow)


def get_advisor_service(uow: AbstractUnitOfWork = Depends(get_uow)) -> AdvisorService:
    return AdvisorService(uow)


def get_client_service(
    uow: AbstractUnitOfWork = Depends(get_uow),
    authorizer: AbstractAuthorizer = Depends(get_authorizer),
) -> ClientService:
    return ClientService(uow, authorizer)


def get_public_booking_service(
    uow: AbstractUnitOfWork = Depends(get_uow),
) -> PublicBookingService:
    return PublicBookingService(uow)
