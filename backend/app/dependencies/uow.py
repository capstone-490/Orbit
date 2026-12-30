# AI-generated changes for client chat; existing code retained.
# No substantial AI-generated code
from __future__ import annotations

from datetime import UTC, datetime

from fastapi import Depends, Request

from app.domain.authorization import AbstractAuthorizer, PrimaryAdvisorAuthorizer
from app.domain.uow import AbstractUnitOfWork
from app.infrastructure.uow import SqlAlchemyUnitOfWork
from app.services.advisors import AdvisorService
from app.services.ai_gateway import AIGateway
from app.services.auth import AuthService
from app.services.availability import AdvisorAvailabilityService
from app.services.client_chat import ClientChatService, get_client_chat_gateway
from app.services.client_presentations import ClientPresentationService
from app.services.clients import ClientService
from app.services.financial_snapshots import FinancialSnapshotService
from app.services.goals import GoalService
from app.services.google_meet import GoogleMeetService
from app.services.meetings import MeetingService
from app.services.notes import NoteService
from app.services.protection_needs import ProtectionNeedService
from app.services.public_booking import PublicBookingService
from app.services.tasks import TaskService
from app.services.timeline import TimelineService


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


def get_client_presentation_service(
    uow: AbstractUnitOfWork = Depends(get_uow),
    authorizer: AbstractAuthorizer = Depends(get_authorizer),
) -> ClientPresentationService:
    return ClientPresentationService(uow, authorizer)


def get_public_booking_service(
    uow: AbstractUnitOfWork = Depends(get_uow),
) -> PublicBookingService:
    return PublicBookingService(uow)


def get_note_service(
    uow: AbstractUnitOfWork = Depends(get_uow),
    authorizer: AbstractAuthorizer = Depends(get_authorizer),
) -> NoteService:
    return NoteService(uow, authorizer)


def get_google_meet_service(
    uow: AbstractUnitOfWork = Depends(get_uow),
) -> GoogleMeetService:
    return GoogleMeetService(uow)


def get_meeting_service(
    uow: AbstractUnitOfWork = Depends(get_uow),
    authorizer: AbstractAuthorizer = Depends(get_authorizer),
    google_meet: GoogleMeetService = Depends(get_google_meet_service),
) -> MeetingService:
    return MeetingService(uow, authorizer, google_meet)


def get_task_service(
    uow: AbstractUnitOfWork = Depends(get_uow),
    authorizer: AbstractAuthorizer = Depends(get_authorizer),
) -> TaskService:
    return TaskService(uow, authorizer)


def get_protection_need_service(
    uow: AbstractUnitOfWork = Depends(get_uow),
    authorizer: AbstractAuthorizer = Depends(get_authorizer),
) -> ProtectionNeedService:
    return ProtectionNeedService(uow, authorizer)


def get_financial_snapshot_service(
    uow: AbstractUnitOfWork = Depends(get_uow),
    authorizer: AbstractAuthorizer = Depends(get_authorizer),
) -> FinancialSnapshotService:
    return FinancialSnapshotService(uow, authorizer)


def get_advisor_availability_service(
    uow: AbstractUnitOfWork = Depends(get_uow),
) -> AdvisorAvailabilityService:
    return AdvisorAvailabilityService(uow)


def get_goal_service(
    uow: AbstractUnitOfWork = Depends(get_uow),
    authorizer: AbstractAuthorizer = Depends(get_authorizer),
) -> GoalService:
    return GoalService(uow, authorizer)


def get_client_chat_service(
    clients: ClientService = Depends(get_client_service),
    notes: NoteService = Depends(get_note_service),
    gateway: AIGateway | None = Depends(get_client_chat_gateway),
) -> ClientChatService:
    return ClientChatService(clients, notes, gateway)


def get_timeline_service(
    uow: AbstractUnitOfWork = Depends(get_uow),
    authorizer: AbstractAuthorizer = Depends(get_authorizer),
) -> TimelineService:
    return TimelineService(uow, authorizer)
