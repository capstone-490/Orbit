# 50% or more AI-generated code
from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Self
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.dependencies.authentication import AuthPrincipal, get_current_principal
from app.dependencies.uow import get_clock, get_uow
from app.domain.entities import (
    AdvisorProfile,
    AvailabilityOverride,
    AvailabilityRule,
    MeetingType,
    PublicBookingLink,
)
from app.domain.repositories import AbstractScheduleRepository
from app.domain.structs import TimeWindow
from app.main import create_application

ORG_ID = UUID("11111111-1111-4111-8111-111111111111")
SUB_ID = UUID("22222222-2222-4222-8222-222222222222")
MEM_ID = UUID("33333333-3333-4333-8333-333333333333")
IDENTITY_ID = UUID("44444444-4444-4444-8444-444444444444")
PROFILE_ID = UUID("55555555-5555-4555-8555-555555555555")

PRINCIPAL = AuthPrincipal(
    identity_id=IDENTITY_ID,
    organization_id=ORG_ID,
    subscription_id=SUB_ID,
    membership_id=MEM_ID,
    email="advisor@example.com",
)

# 2026-12-07 15:00 UTC -> 10:00 EST in America/Toronto
DEFAULT_NOW = datetime(2026, 12, 7, 15, 0, tzinfo=UTC)
TORONTO = ZoneInfo("America/Toronto")


class FakeScheduleRepository(AbstractScheduleRepository):
    def __init__(self) -> None:
        self.rules: list[AvailabilityRule] = []
        self.overrides: list[AvailabilityOverride] = []
        self.busy: list[TimeWindow] = []

    async def get_active_booking_link(
        self, public_token: str, now: datetime
    ) -> tuple[PublicBookingLink, MeetingType, str] | None:
        return None

    async def get_advisor_rules(
        self, organization_id: UUID, advisor_membership_id: UUID
    ) -> list[AvailabilityRule]:
        return [
            r
            for r in self.rules
            if r.organization_id == organization_id
            and r.advisor_membership_id == advisor_membership_id
            and r.is_active
        ]

    async def get_advisor_overrides(
        self,
        organization_id: UUID,
        advisor_membership_id: UUID,
        start_date: date,
        end_date: date,
    ) -> list[AvailabilityOverride]:
        return [
            o
            for o in self.overrides
            if o.organization_id == organization_id
            and o.advisor_membership_id == advisor_membership_id
            and start_date <= o.override_date <= end_date
        ]

    async def get_opaque_busy_windows(
        self,
        organization_id: UUID,
        advisor_membership_id: UUID,
        search_window: TimeWindow,
        now: datetime,
        exclude_booking_id: UUID | None = None,
    ) -> list[TimeWindow]:
        return [w for w in self.busy if w.overlaps(search_window)]

    async def ensure_advisor_defaults(
        self,
        *,
        organization_id: UUID,
        subscription_id: UUID,
        advisor_membership_id: UUID,
        display_name: str,
        timezone: str,
        now: datetime,
        token_prefix: str | None = None,
    ) -> list[str]:
        return []

    async def replace_default_rules(
        self,
        organization_id: UUID,
        advisor_membership_id: UUID,
        rules: list[AvailabilityRule],
    ) -> None:
        self.rules = [
            r
            for r in self.rules
            if not (
                r.organization_id == organization_id
                and r.advisor_membership_id == advisor_membership_id
                and r.valid_until is None
            )
        ] + list(rules)

    async def delete_period_schedule(
        self,
        organization_id: UUID,
        advisor_membership_id: UUID,
        *,
        valid_from: date,
        valid_until: date,
        vacation_reason: str,
    ) -> None:
        self.rules = [
            r
            for r in self.rules
            if not (
                r.organization_id == organization_id
                and r.advisor_membership_id == advisor_membership_id
                and r.valid_from == valid_from
                and r.valid_until == valid_until
            )
        ]
        self.overrides = [
            o
            for o in self.overrides
            if not (
                o.organization_id == organization_id
                and o.advisor_membership_id == advisor_membership_id
                and o.reason == vacation_reason
            )
        ]

    async def add_rules(self, rules: list[AvailabilityRule]) -> None:
        self.rules.extend(rules)

    async def delete_day_overrides(
        self,
        organization_id: UUID,
        advisor_membership_id: UUID,
        override_date: date,
        *,
        reason: str | None = None,
    ) -> None:
        self.overrides = [
            o
            for o in self.overrides
            if not (
                o.organization_id == organization_id
                and o.advisor_membership_id == advisor_membership_id
                and o.override_date == override_date
                and (reason is None or o.reason == reason)
            )
        ]

    async def add_overrides(self, overrides: list[AvailabilityOverride]) -> None:
        self.overrides.extend(overrides)


class FakeAdvisorRepository:
    def __init__(self, timezone: str = "America/Toronto") -> None:
        self.profile = AdvisorProfile(
            id=PROFILE_ID,
            organization_id=ORG_ID,
            membership_id=MEM_ID,
            display_name="Advisor One",
            timezone=timezone,
        )

    async def get_by_membership_id(
        self, organization_id: UUID, membership_id: UUID, *, for_update: bool = False
    ) -> AdvisorProfile | None:
        if (
            self.profile.organization_id == organization_id
            and self.profile.membership_id == membership_id
        ):
            return self.profile
        return None


class FakeUnitOfWork:
    def __init__(self) -> None:
        self.schedules = FakeScheduleRepository()
        self.advisors = FakeAdvisorRepository()
        self.tenant_contexts: list[tuple[UUID | None, UUID | None, str | None]] = []
        self.commits = 0

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        return None

    async def set_tenant_context(
        self,
        organization_id: UUID | None,
        *,
        bypass_rls: bool = False,
        actor_id: UUID | None = None,
        actor_type: str | None = None,
    ) -> None:
        self.tenant_contexts.append((organization_id, actor_id, actor_type))

    async def commit(self) -> None:
        self.commits += 1

    async def rollback(self) -> None:
        return None


@pytest.fixture
def fake_uow() -> FakeUnitOfWork:
    return FakeUnitOfWork()


@pytest.fixture
def clock() -> dict[str, datetime]:
    return {"now": DEFAULT_NOW}


@pytest.fixture
def unauth_client(fake_uow: FakeUnitOfWork, clock: dict[str, datetime]):
    app = create_application()
    app.dependency_overrides[get_uow] = lambda: fake_uow
    app.dependency_overrides[get_clock] = lambda: clock["now"]
    with TestClient(app, base_url="http://testserver/api/v2") as c:
        yield c


@pytest.fixture
def client(fake_uow: FakeUnitOfWork, clock: dict[str, datetime]):
    app = create_application()
    app.dependency_overrides[get_uow] = lambda: fake_uow
    app.dependency_overrides[get_clock] = lambda: clock["now"]
    app.dependency_overrides[get_current_principal] = lambda: PRINCIPAL
    with TestClient(app, base_url="http://testserver/api/v2") as c:
        yield c


def _by_date(groups: list[dict]) -> dict[str, tuple[str, list[list[float]]]]:
    return {day: (g["type"], g["availability"]) for g in groups for day in g["dates"]}


def test_routes_require_v2_authentication(unauth_client: TestClient) -> None:
    assert unauth_client.get("/availability/default").status_code == 401
    assert (
        unauth_client.get(
            "/availability", params={"start": "2027-01-04", "end": "2027-01-08"}
        ).status_code
        == 401
    )


def test_default_scheme_lifecycle_and_tenant_context(
    client: TestClient, fake_uow: FakeUnitOfWork
) -> None:
    assert client.get("/availability/default").status_code == 404

    payload = {
        "timezone": "America/Toronto",
        "blocks": [
            {
                "days": ["monday", "tuesday", "monday"],  # duplicate day deduplicated
                "start_time": "09:00",
                "end_time": "12:00",
            },
            {
                "days": ["monday", "tuesday"],
                "start_time": "13:00",
                "end_time": "17:00",
            },
        ],
    }
    assert client.put("/availability/default", json=payload).status_code == 204
    assert len(fake_uow.schedules.rules) == 4
    assert fake_uow.tenant_contexts[-1] == (ORG_ID, MEM_ID, "membership")

    resp = client.get("/availability/default")
    assert resp.status_code == 200
    assert resp.json() == {
        "timezone": "America/Toronto",
        "blocks": [
            {
                "days": ["monday", "tuesday"],
                "start_time": "09:00:00",
                "end_time": "12:00:00",
            },
            {
                "days": ["monday", "tuesday"],
                "start_time": "13:00:00",
                "end_time": "17:00:00",
            },
        ],
    }


def test_precedence_day_over_week_over_month_over_default(
    client: TestClient,
) -> None:
    # Default: Mon-Fri 09:00-17:00
    assert (
        client.put(
            "/availability/default",
            json={
                "timezone": "America/Toronto",
                "blocks": [
                    {
                        "days": [
                            "monday",
                            "tuesday",
                            "wednesday",
                            "thursday",
                            "friday",
                        ],
                        "start_time": "09:00",
                        "end_time": "17:00",
                    }
                ],
            },
        ).status_code
        == 204
    )
    # Month 2027-01: Mon-Thu 10:00-16:00 (Fridays off)
    assert (
        client.put(
            "/availability/months/2027-01",
            json={
                "timezone": "America/Toronto",
                "blocks": [
                    {
                        "days": ["monday", "tuesday", "wednesday", "thursday"],
                        "start_time": "10:00",
                        "end_time": "16:00",
                    }
                ],
            },
        ).status_code
        == 204
    )
    # Week of 2027-01-04 (Mon-Sun): Mon-Tue 08:00-12:00
    assert (
        client.put(
            "/availability/weeks/2027-01-06",
            json={
                "timezone": "America/Toronto",
                "blocks": [
                    {
                        "days": ["monday", "tuesday"],
                        "start_time": "08:00",
                        "end_time": "12:00",
                    }
                ],
            },
        ).status_code
        == 204
    )
    # Day 2027-01-05 (Tue): vacation preset
    assert (
        client.put(
            "/availability/days/2027-01-05", json={"preset": "vacation"}
        ).status_code
        == 204
    )

    resp = client.get(
        "/availability", params={"start": "2027-01-04", "end": "2027-01-12"}
    )
    assert resp.status_code == 200
    by_day = _by_date(resp.json())

    assert by_day["2027-01-04"] == ("normal", [[8.0, 12.0]])  # week scheme
    assert by_day["2027-01-05"] == ("vacation", [])  # day override beats week
    assert by_day["2027-01-06"] == ("normal", [])  # omitted from week scheme
    assert by_day["2027-01-11"] == ("normal", [[10.0, 16.0]])  # month scheme

    # Clearing week restores month scheme on 2027-01-04
    assert client.delete("/availability/weeks/2027-01-04").status_code == 204
    resp_after = client.get(
        "/availability", params={"start": "2027-01-04", "end": "2027-01-04"}
    )
    assert _by_date(resp_after.json())["2027-01-04"] == ("normal", [[10.0, 16.0]])


def test_day_breaks_subtract_and_clear_independently_of_custom_hours(
    client: TestClient, fake_uow: FakeUnitOfWork
) -> None:
    assert (
        client.put(
            "/availability/days/2027-01-04",
            json={
                "timezone": "America/Toronto",
                "windows": [{"start_time": "09:00", "end_time": "17:00"}],
            },
        ).status_code
        == 204
    )
    assert (
        client.post(
            "/availability/days/2027-01-04/breaks",
            json={
                "timezone": "America/Toronto",
                "windows": [{"start_time": "12:00", "end_time": "13:00"}],
            },
        ).status_code
        == 204
    )
    # Also simulate an existing busy meeting from 15:00-16:00 EST
    fake_uow.schedules.busy.append(
        TimeWindow(
            datetime(2027, 1, 4, 15, 0, tzinfo=TORONTO),
            datetime(2027, 1, 4, 16, 0, tzinfo=TORONTO),
        )
    )

    resp = client.get(
        "/availability", params={"start": "2027-01-04", "end": "2027-01-04"}
    )
    assert _by_date(resp.json())["2027-01-04"] == (
        "normal",
        [[9.0, 12.0], [13.0, 15.0], [16.0, 17.0]],
    )

    # Clearing breaks preserves custom hours (still minus busy meeting)
    assert client.delete("/availability/days/2027-01-04/breaks").status_code == 204
    resp_after = client.get(
        "/availability", params={"start": "2027-01-04", "end": "2027-01-04"}
    )
    assert _by_date(resp_after.json())["2027-01-04"] == (
        "normal",
        [[9.0, 15.0], [16.0, 17.0]],
    )


def test_past_day_check_respects_local_timezone_not_utc(
    client: TestClient, clock: dict[str, datetime]
) -> None:
    # 2026-12-08 02:00 UTC is still 2026-12-07 21:00 EST in America/Toronto
    clock["now"] = datetime(2026, 12, 8, 2, 0, tzinfo=UTC)

    same_local_day = client.put(
        "/availability/days/2026-12-07",
        json={
            "timezone": "America/Toronto",
            "windows": [{"start_time": "09:00", "end_time": "12:00"}],
        },
    )
    assert same_local_day.status_code == 204

    yesterday = client.put(
        "/availability/days/2026-12-06",
        json={"preset": "vacation"},
    )
    assert yesterday.status_code == 422


@pytest.mark.parametrize(
    ("method", "path", "kwargs"),
    [
        (
            "put",
            "/availability/default",
            {
                "json": {
                    "timezone": "America/Toronto",
                    "blocks": [
                        {
                            "days": ["monday"],
                            "start_time": "09:00",
                            "end_time": "12:00",
                        },
                        {
                            "days": ["monday"],
                            "start_time": "11:00",
                            "end_time": "14:00",
                        },
                    ],
                }
            },
        ),
        (
            "put",
            "/availability/default",
            {
                "json": {
                    "timezone": "Mars/Olympus",
                    "blocks": [
                        {"days": ["monday"], "start_time": "09:00", "end_time": "12:00"}
                    ],
                }
            },
        ),
        (
            "put",
            "/availability/months/2027-13",
            {"json": {"preset": "vacation"}},
        ),
        (
            "get",
            "/availability",
            {"params": {"start": "2027-01-01", "end": "2027-06-01"}},
        ),
    ],
)
def test_validation_rejects_invalid_inputs(
    client: TestClient, method: str, path: str, kwargs: dict
) -> None:
    resp = getattr(client, method)(path, **kwargs)
    assert resp.status_code == 422
