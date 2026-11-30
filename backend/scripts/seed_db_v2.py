from __future__ import annotations

import asyncio
import logging
import os
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import settings
from app.dependencies.authentication import AuthPrincipal
from app.dependencies.uow import get_clock
from app.domain.enums import (
    MeetingMode,
    OnboardingStage,
    TaskPriority,
    TaskStatus,
    TaskType,
)
from app.domain.exceptions import DuplicateEmailError
from app.domain.structs import TimeWindow
from app.infrastructure.database import build_async_engine, build_session_factory
from app.infrastructure.tables import advisor_profiles_table as ap
from app.infrastructure.tables import identities_table as i
from app.infrastructure.tables import memberships_table as m
from app.infrastructure.tables import organizations_table as o
from app.infrastructure.tables import subscriptions_table as s
from app.infrastructure.uow import SqlAlchemyUnitOfWork
from app.services.auth import AuthService
from app.services.clients import ClientService
from app.services.feature_flags import FeatureFlagService
from app.services.meetings import MeetingService
from app.services.notes import NoteService
from app.services.tasks import TaskService

logging.basicConfig(level=logging.INFO, format="[seed_db] %(message)s")
logger = logging.getLogger("seed_db")

LUNCH_OVERRIDE_REASON = "Lunch break"
LUNCH_HORIZON_DAYS = 60


@dataclass(frozen=True, slots=True)
class SeedClientSpec:
    display_name: str
    email: str
    phone: str
    occupation: str
    onboarding_stage: OnboardingStage


@dataclass(frozen=True, slots=True)
class SeedAdvisorSpec:
    email: str
    password: str
    display_name: str
    organization_name: str
    timezone: str
    token_prefix: str
    clients: tuple[SeedClientSpec, SeedClientSpec]
    follow_up_title: str
    task_title: str
    note_title: str
    note_content: str
    meeting_title: str
    meeting_category: str
    meeting_agenda: str
    meeting_hour_utc: int


SEED_ADVISORS: tuple[SeedAdvisorSpec, ...] = (
    SeedAdvisorSpec(
        email=os.getenv("SEED_ADVISOR_EMAIL", "advisor@orbit.ca"),
        password=os.getenv("SEED_ADVISOR_PASSWORD", "OrbitDevPass123!"),
        display_name=os.getenv("SEED_ADVISOR_NAME", "Alex Amaze"),
        organization_name=os.getenv("SEED_ORG_NAME", "Demo Orbit Advisory"),
        timezone=os.getenv("SEED_TIMEZONE", "America/Toronto"),
        token_prefix=os.getenv("SEED_BOOKING_TOKEN_PREFIX", "demo"),
        clients=(
            SeedClientSpec(
                display_name="Claire Moreau",
                email="claire.moreau@example.ca",
                phone="514-555-0142",
                occupation="Software Architect",
                onboarding_stage=OnboardingStage.FINANCIAL_NEEDS_ANALYSIS,
            ),
            SeedClientSpec(
                display_name="Marcus Chen",
                email="marcus.chen@example.ca",
                phone="416-555-0198",
                occupation="Clinic Director",
                onboarding_stage=OnboardingStage.INVESTMENT_EDUCATION,
            ),
        ),
        follow_up_title="Review RRSP contribution room and tax slip summary",
        task_title="Prepare TFSA vs RRSP comparison deck",
        note_title="Initial Discovery Notes — Claire",
        note_content="Org 1 private note: targeting retirement at age 60, moderate growth profile.",
        meeting_title="Financial Needs Analysis — Claire Moreau",
        meeting_category="financial_needs_analysis",
        meeting_agenda="Review cash flow, insurance coverage, and retirement timeline.",
        meeting_hour_utc=15,
    ),
    SeedAdvisorSpec(
        email=os.getenv("SEED_ADVISOR_2_EMAIL", "advisor2@orbit.ca"),
        password=os.getenv("SEED_ADVISOR_2_PASSWORD", "OrbitDevPass123!"),
        display_name=os.getenv("SEED_ADVISOR_2_NAME", "Beatrice Clavine"),
        organization_name=os.getenv("SEED_ORG_2_NAME", "Demo2 Wealth Partners"),
        timezone=os.getenv("SEED_ADVISOR_2_TIMEZONE", "America/Vancouver"),
        token_prefix=os.getenv("SEED_BOOKING_TOKEN_PREFIX_2", "demo2"),
        clients=(
            SeedClientSpec(
                display_name="Sophie Laurent",
                email="sophie.laurent@example.ca",
                phone="604-555-0174",
                occupation="Operations VP",
                onboarding_stage=OnboardingStage.TAX_EDUCATION,
            ),
            SeedClientSpec(
                display_name="Liam O'Connor",
                email="liam.oconnor@example.ca",
                phone="587-555-0129",
                occupation="Civil Engineer",
                onboarding_stage=OnboardingStage.FINANCIAL_PLAN,
            ),
        ),
        follow_up_title="Send corporate dividend vs salary tax breakdown",
        task_title="Finalize estate beneficiary checklist for Liam",
        note_title="Confidential Tax Strategy — Sophie",
        note_content="Org 2 private note: evaluating HoldCo structure and IPP eligibility.",
        meeting_title="Tax Education — Sophie Laurent",
        meeting_category="tax_education",
        meeting_agenda="Walk through small-business deduction limits and passive income rules.",
        meeting_hour_utc=18,
    ),
)


async def _ensure_advisor_schedule_defaults(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    token_prefix_by_email: dict[str, str],
    now: datetime,
) -> dict[str, list[str]]:
    tokens_by_email: dict[str, list[str]] = {}
    normalized_prefixes = {
        email.lower(): prefix for email, prefix in token_prefix_by_email.items()
    }

    advisors_stmt = (
        select(
            m.c.organization_id,
            s.c.id.label("subscription_id"),
            m.c.id.label("membership_id"),
            func.lower(i.c.email).label("email"),
            ap.c.display_name,
            ap.c.timezone,
        )
        .select_from(m)
        .join(
            i,
            and_(
                i.c.id == m.c.identity_id,
                i.c.status == "active",
                i.c.deleted_at.is_(None),
            ),
        )
        .join(o, and_(o.c.id == m.c.organization_id, o.c.status == "active"))
        .join(
            s,
            and_(
                s.c.organization_id == m.c.organization_id,
                s.c.is_default.is_(True),
                s.c.status == "active",
            ),
        )
        .join(
            ap,
            and_(
                ap.c.organization_id == m.c.organization_id,
                ap.c.membership_id == m.c.id,
            ),
        )
        .where(m.c.status == "active")
    )

    async with session_factory() as session, session.begin():
        await session.execute(
            select(
                func.set_config("app.current_org_id", "", True),
                func.set_config("app.bypass_rls", "on", True),
            )
        )
        advisors = (await session.execute(advisors_stmt)).mappings().all()

    for adv in advisors:
        email: str | None = adv["email"]
        async with SqlAlchemyUnitOfWork(session_factory) as tenant_uow:
            await tenant_uow.set_tenant_context(
                adv["organization_id"],
                actor_id=adv["membership_id"],
                actor_type="membership",
            )
            tokens = await tenant_uow.schedules.ensure_advisor_defaults(
                organization_id=adv["organization_id"],
                subscription_id=adv["subscription_id"],
                advisor_membership_id=adv["membership_id"],
                display_name=adv["display_name"],
                timezone=adv["timezone"],
                now=now,
                token_prefix=normalized_prefixes.get(email) if email else None,
            )
            await tenant_uow.commit()
            if email:
                tokens_by_email[email] = tokens

    return tokens_by_email


async def _seed_advisor_workspace(
    session_factory,
    *,
    principal: AuthPrincipal,
    spec: SeedAdvisorSpec,
    now: datetime,
) -> list[str]:
    """Seeds starter clients, a note, a follow-up, a general task, and a meeting if empty."""
    client_service = ClientService(SqlAlchemyUnitOfWork(session_factory))
    existing_clients = await client_service.list_clients(principal, limit=10)
    if existing_clients:
        return [str(c.id) for c in existing_clients]

    c1_spec, c2_spec = spec.clients
    c1 = await client_service.create_client(
        principal,
        display_name=c1_spec.display_name,
        email=c1_spec.email,
        phone=c1_spec.phone,
        occupation=c1_spec.occupation,
        onboarding_stage=c1_spec.onboarding_stage,
    )
    c2 = await client_service.create_client(
        principal,
        display_name=c2_spec.display_name,
        email=c2_spec.email,
        phone=c2_spec.phone,
        occupation=c2_spec.occupation,
        onboarding_stage=c2_spec.onboarding_stage,
    )

    note_service = NoteService(SqlAlchemyUnitOfWork(session_factory))
    await note_service.create_note(
        principal,
        client_id=c1.id,
        title=spec.note_title,
        content=spec.note_content,
    )

    task_service = TaskService(SqlAlchemyUnitOfWork(session_factory))
    await task_service.create_task(
        principal,
        title=spec.follow_up_title,
        task_type=TaskType.FOLLOW_UP,
        client_id=c1.id,
        priority=TaskPriority.HIGH,
        onboarding_stage=c1_spec.onboarding_stage,
        due_at=now + timedelta(days=1),
        task_status=TaskStatus.TODO,
        now=now,
    )
    await task_service.create_task(
        principal,
        title=spec.task_title,
        task_type=TaskType.GENERAL,
        client_id=c2.id,
        priority=TaskPriority.MEDIUM,
        due_at=now + timedelta(days=3),
        task_status=TaskStatus.IN_PROGRESS,
        now=now,
    )

    meeting_service = MeetingService(SqlAlchemyUnitOfWork(session_factory))
    next_meeting_start = (now + timedelta(days=2)).replace(
        hour=spec.meeting_hour_utc, minute=0, second=0, microsecond=0
    )
    await meeting_service.create_meeting(
        principal,
        title=spec.meeting_title,
        scheduled_window=TimeWindow(
            next_meeting_start, next_meeting_start + timedelta(minutes=30)
        ),
        client_id=c1.id,
        meeting_mode=MeetingMode.VIDEO,
        category=spec.meeting_category,
        agenda=spec.meeting_agenda,
    )

    logger.info(
        "Seeded starter clients, note, tasks, and meeting for %s (%s)",
        spec.email,
        spec.organization_name,
    )
    return [str(c1.id), str(c2.id)]


async def seed() -> None:
    if os.getenv("ENVIRONMENT", "development").lower() == "production" and (
        os.getenv("SEED_DB_ALLOW_PROD", "false").lower() != "true"
    ):
        logger.warning("Skipping seed_db in production environment.")
        return

    engine = build_async_engine(
        settings.sqlalchemy_database_uri,
        pool_size=settings.DB_POOL_SIZE,
        max_overflow=settings.DB_MAX_OVERFLOW,
    )
    session_factory = build_session_factory(engine)
    now = get_clock()

    try:
        ff_service = FeatureFlagService(SqlAlchemyUnitOfWork(session_factory))
        seeded_flags = await ff_service.seed_from_config()
        if seeded_flags:
            logger.info("Seeded %d feature flag(s).", seeded_flags)

        auth_service = AuthService(SqlAlchemyUnitOfWork(session_factory))
        principals_by_email: dict[str, tuple[SeedAdvisorSpec, AuthPrincipal]] = {}

        for spec in SEED_ADVISORS:
            try:
                session_record = await auth_service.register_advisor(
                    display_name=spec.display_name,
                    email=spec.email,
                    password=spec.password,
                    organization_name=spec.organization_name,
                    timezone=spec.timezone,
                    booking_token_prefix=spec.token_prefix,
                )
                logger.info(
                    "Created advisor %s in org '%s' (%s)",
                    spec.email,
                    spec.organization_name,
                    session_record.organization_id,
                )
            except DuplicateEmailError:
                login_res = await auth_service.issue_session_for_verified_email(
                    spec.email
                )
                session_record = login_res.session
                logger.info(
                    "Advisor %s already exists in org %s",
                    spec.email,
                    session_record.organization_id,
                )

            principals_by_email[spec.email.lower()] = (
                spec,
                AuthPrincipal(
                    identity_id=session_record.identity_id,
                    organization_id=session_record.organization_id,
                    subscription_id=session_record.subscription_id,
                    membership_id=session_record.membership_id,
                    email=session_record.email,
                ),
            )

        token_prefix_by_email = {
            spec.email.lower(): spec.token_prefix for spec in SEED_ADVISORS
        }
        tokens_by_email = await _ensure_advisor_schedule_defaults(
            session_factory,
            token_prefix_by_email=token_prefix_by_email,
            now=now,
        )

        logger.info("Seed complete:")
        for email, (spec, principal) in principals_by_email.items():
            client_ids = await _seed_advisor_workspace(
                session_factory,
                principal=principal,
                spec=spec,
                now=now,
            )
            logger.info(
                "  [%s] %s / %s | org=%s | clients=%s",
                spec.organization_name,
                spec.email,
                spec.password,
                principal.organization_id,
                ", ".join(client_ids),
            )
            for token in tokens_by_email.get(email, []):
                logger.info("    -> /book-meeting/%s", token)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed())
