# 50% or more AI-generated code
from datetime import UTC, date, datetime, time
from uuid import uuid7

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import bindparam, text
from sqlalchemy.dialects.postgresql import TSTZRANGE, Range
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.v2.routers import availability
from app.auth import get_current_advisor
from app.dependencies.advisor import LEGACY_ADVISOR_ISSUER, get_current_membership
from app.dependencies.uow import get_clock, get_uow
from app.domain.entities import AvailabilityRule
from app.infrastructure.uow import SqlAlchemyUnitOfWork
from app.services.availability import rules_for_date
from tests.integration.test_repositories import seeded_tenant  # noqa: F401

NOW = datetime(2099, 11, 20, 12, tzinfo=UTC)
WEEKDAYS_9_TO_5 = {
    "timezone": "America/New_York",
    "blocks": [
        {
            "days": ["monday", "tuesday", "wednesday", "thursday", "friday"],
            "start_time": "09:00",
            "end_time": "12:00",
        },
        {
            "days": ["monday", "tuesday", "wednesday", "thursday", "friday"],
            "start_time": "12:30",
            "end_time": "17:00",
        },
    ],
}
MORNINGS = {
    "blocks": [
        {"days": ["monday", "wednesday"], "start_time": "08:00", "end_time": "11:00"}
    ]
}


# ------------------------------------------------------------ rules_for_date


def _rule(dow: int, valid_from: date, valid_until: date | None) -> AvailabilityRule:
    return AvailabilityRule(
        id=uuid7(),
        organization_id=uuid7(),
        advisor_membership_id=uuid7(),
        day_of_week=dow,
        start_time=time(9),
        end_time=time(17),
        timezone="America/New_York",
        valid_from=valid_from,
        valid_until=valid_until,
    )


def test_default_rules_apply_when_nothing_is_dated():
    default = _rule(1, date(1970, 1, 1), None)

    assert rules_for_date([default], date(2099, 12, 7)) == ([default], True)


def test_month_replaces_default_even_on_days_it_leaves_empty():
    default_mon = _rule(1, date(1970, 1, 1), None)
    default_tue = _rule(2, date(1970, 1, 1), None)
    december_mon = _rule(1, date(2099, 12, 1), date(2099, 12, 31))
    rules = [default_mon, default_tue, december_mon]

    assert rules_for_date(rules, date(2099, 12, 7)) == ([december_mon], False)
    # December has no Tuesday hours, so the default does not leak through
    assert rules_for_date(rules, date(2099, 12, 8)) == ([], False)
    assert rules_for_date(rules, date(2100, 1, 4)) == ([default_mon], True)


def test_week_beats_month():
    december = _rule(1, date(2099, 12, 1), date(2099, 12, 31))
    week = _rule(1, date(2099, 12, 7), date(2099, 12, 13))

    assert rules_for_date([december, week], date(2099, 12, 7)) == ([week], False)
    assert rules_for_date([december, week], date(2099, 12, 14)) == ([december], False)


# ------------------------------------------------------------------ routes


@pytest.fixture
async def http(
    session_factory: async_sessionmaker[AsyncSession],
    seeded_tenant: dict[str, object],  # noqa: F811
):
    app = FastAPI()
    app.include_router(availability.router)
    app.dependency_overrides[get_uow] = lambda: SqlAlchemyUnitOfWork(session_factory)
    app.dependency_overrides[get_clock] = lambda: NOW
    app.dependency_overrides[get_current_membership] = lambda: {
        "organization_id": seeded_tenant["org_id"],
        "subscription_id": seeded_tenant["sub_id"],
        "membership_id": seeded_tenant["advisor_id"],
    }
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        yield client


async def _groups(http: AsyncClient, start: str, end: str) -> list[dict]:
    response = await http.get("/availability", params={"start": start, "end": end})
    assert response.status_code == 200
    return response.json()


async def test_default_scheme_round_trip(http: AsyncClient):
    assert (await http.get("/availability/default")).status_code == 404

    assert (
        await http.put("/availability/default", json=WEEKDAYS_9_TO_5)
    ).status_code == 204
    scheme = (await http.get("/availability/default")).json()

    assert scheme["timezone"] == "America/New_York"
    assert [
        (b["start_time"], b["end_time"], len(b["days"])) for b in scheme["blocks"]
    ] == [
        ("09:00:00", "12:00:00", 5),
        ("12:30:00", "17:00:00", 5),
    ]

    # editing replaces it
    await http.put("/availability/default", json=MORNINGS)
    scheme = (await http.get("/availability/default")).json()
    assert scheme["blocks"] == [
        {
            "days": ["monday", "wednesday"],
            "start_time": "08:00:00",
            "end_time": "11:00:00",
        }
    ]


async def test_default_week_groups_weekdays_and_weekends(http: AsyncClient):
    await http.put("/availability/default", json=WEEKDAYS_9_TO_5)

    # Mon Nov 30 2099 .. Sun Dec 6 2099
    assert await _groups(http, "2099-11-30", "2099-12-06") == [
        {
            "type": "default",
            "availability": [[9.0, 12.0], [12.5, 17.0]],
            "dates": [
                "2099-11-30",
                "2099-12-01",
                "2099-12-02",
                "2099-12-03",
                "2099-12-04",
            ],
        },
        {"type": "default", "availability": [], "dates": ["2099-12-05", "2099-12-06"]},
    ]


async def test_layers_apply_in_order_and_clear(http: AsyncClient):
    await http.put("/availability/default", json=WEEKDAYS_9_TO_5)
    assert (
        await http.put("/availability/months/2099-12", json=MORNINGS)
    ).status_code == 204
    # Thursday Dec 10 normalises to the week of Mon Dec 7
    assert (
        await http.put("/availability/weeks/2099-12-10", json={"preset": "vacation"})
    ).status_code == 204
    day = {"windows": [{"start_time": "13:00", "end_time": "15:30"}]}
    assert (
        await http.put("/availability/days/2099-12-16", json=day)
    ).status_code == 204

    groups = await _groups(http, "2099-11-30", "2099-12-16")
    by_date = {d: (g["type"], g["availability"]) for g in groups for d in g["dates"]}

    assert by_date["2099-11-30"] == ("default", [[9.0, 12.0], [12.5, 17.0]])
    assert by_date["2099-12-02"] == ("normal", [[8.0, 11.0]])  # December, Wednesday
    assert by_date["2099-12-01"] == ("normal", [])  # December has no Tuesday hours
    assert by_date["2099-12-09"] == ("vacation", [])  # vacation week
    assert by_date["2099-12-14"] == ("normal", [[8.0, 11.0]])  # back to December
    assert by_date["2099-12-16"] == ("normal", [[13.0, 15.5]])  # the custom day

    # clearing each layer falls back to the next one down
    assert (await http.delete("/availability/days/2099-12-16")).status_code == 204
    assert (await http.delete("/availability/weeks/2099-12-07")).status_code == 204
    groups = await _groups(http, "2099-12-09", "2099-12-16")
    assert all(
        g["type"] == "normal" and g["availability"] == [[8.0, 11.0]]
        for g in groups
        if "2099-12-09" in g["dates"] or "2099-12-16" in g["dates"]
    )

    assert (await http.delete("/availability/months/2099-12")).status_code == 204
    groups = await _groups(http, "2099-12-01", "2099-12-07")
    assert {g["type"] for g in groups} == {"default"}


async def test_single_vacation_day(http: AsyncClient):
    await http.put("/availability/default", json=WEEKDAYS_9_TO_5)
    await http.put("/availability/days/2099-12-01", json={"preset": "vacation"})

    assert await _groups(http, "2099-12-01", "2099-12-01") == [
        {"type": "vacation", "availability": [], "dates": ["2099-12-01"]}
    ]


async def test_one_off_breaks_keep_the_rest_of_the_day(http: AsyncClient):
    await http.put("/availability/default", json=WEEKDAYS_9_TO_5)
    breaks = {
        "windows": [
            {"start_time": "10:00", "end_time": "10:15"},
            {"start_time": "14:00", "end_time": "14:30"},
        ]
    }

    response = await http.post("/availability/days/2099-12-01/breaks", json=breaks)

    assert response.status_code == 204
    assert await _groups(http, "2099-12-01", "2099-12-01") == [
        {
            "type": "normal",
            "availability": [[9.0, 10.0], [10.25, 12.0], [12.5, 14.0], [14.5, 17.0]],
            "dates": ["2099-12-01"],
        }
    ]

    # removing the breaks puts the day back to the default
    response = await http.delete("/availability/days/2099-12-01/breaks")
    assert response.status_code == 204
    groups = await _groups(http, "2099-12-01", "2099-12-01")
    assert groups[0]["type"] == "default"


async def test_clearing_breaks_keeps_custom_hours(http: AsyncClient):
    day = {"windows": [{"start_time": "13:00", "end_time": "16:00"}]}
    await http.put("/availability/days/2099-12-02", json=day)
    breaks = {"windows": [{"start_time": "14:00", "end_time": "14:30"}]}
    await http.post("/availability/days/2099-12-02/breaks", json=breaks)

    groups = await _groups(http, "2099-12-02", "2099-12-02")
    assert groups[0]["availability"] == [[13.0, 14.0], [14.5, 16.0]]

    await http.delete("/availability/days/2099-12-02/breaks")
    groups = await _groups(http, "2099-12-02", "2099-12-02")
    assert groups[0]["availability"] == [[13.0, 16.0]]


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("put", "/availability/months/2099-13", MORNINGS),
        ("put", "/availability/months/2020-01", MORNINGS),  # already over
        ("put", "/availability/days/2020-01-01", {"preset": "vacation"}),
        ("put", "/availability/default", {"timezone": "Mars/Base", **MORNINGS}),
        (
            "put",
            "/availability/default",
            {
                "blocks": [
                    {"days": ["monday"], "start_time": "12:00", "end_time": "09:00"}
                ]
            },
        ),
        (
            "put",
            "/availability/default",
            {
                "blocks": [
                    {"days": ["monday"], "start_time": "09:00", "end_time": "12:00"},
                    {"days": ["monday"], "start_time": "11:00", "end_time": "13:00"},
                ]
            },
        ),
        ("put", "/availability/weeks/2099-12-07", {"preset": "holiday"}),
        ("post", "/availability/days/2099-12-01/breaks", {"windows": []}),
        (
            "post",
            "/availability/days/2020-01-01/breaks",
            {"windows": [{"start_time": "10:00", "end_time": "10:15"}]},
        ),
        ("get", "/availability?start=2099-12-10&end=2099-12-01", None),
    ],
)
async def test_invalid_requests_return_422(http: AsyncClient, method, path, body):
    kwargs = {"json": body} if body is not None else {}
    response = await http.request(method.upper(), path, **kwargs)

    assert response.status_code == 422


async def test_booked_meetings_are_taken_out_of_the_hours(
    http: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    seeded_tenant: dict[str, object],  # noqa: F811
):
    await http.put("/availability/default", json=WEEKDAYS_9_TO_5)
    # 10:00-11:00 New York time on Tuesday Dec 1 2099
    meeting = Range(
        datetime(2099, 12, 1, 15, tzinfo=UTC),
        datetime(2099, 12, 1, 16, tzinfo=UTC),
        bounds="[)",
    )
    async with SqlAlchemyUnitOfWork(session_factory) as uow:
        await uow.set_tenant_context(seeded_tenant["org_id"])  # type: ignore[arg-type]
        assert uow._session is not None
        await uow._session.execute(
            text(
                """
                INSERT INTO meetings (
                    organization_id, subscription_id, advisor_membership_id,
                    title, is_busy, organizer_membership_id, scheduled_range,
                    status
                ) VALUES (
                    :org_id, :sub_id, :adv_id, 'Client review', TRUE, :adv_id,
                    :range, 'active'
                )
                """
            ).bindparams(bindparam("range", type_=TSTZRANGE)),
            {
                "org_id": seeded_tenant["org_id"],
                "sub_id": seeded_tenant["sub_id"],
                "adv_id": seeded_tenant["advisor_id"],
                "range": meeting,
            },
        )
        await uow.commit()

    groups = await _groups(http, "2099-12-01", "2099-12-01")

    assert groups == [
        {
            "type": "default",
            "availability": [[9.0, 10.0], [11.0, 12.0], [12.5, 17.0]],
            "dates": ["2099-12-01"],
        }
    ]


# ------------------------------------------------- logged-in advisor bridge


@pytest.fixture
async def v1_advisor_id(session_factory: async_sessionmaker[AsyncSession]) -> int:
    async with SqlAlchemyUnitOfWork(session_factory) as uow:
        assert uow._session is not None
        advisor_id = (
            await uow._session.execute(
                text(
                    "INSERT INTO t_advisors (username, email, password_hash) "
                    "VALUES ('jdoe', :email, 'x') RETURNING id"
                ),
                {"email": f"{uuid7().hex}@example.com"},
            )
        ).scalar_one()
        await uow.commit()
    return advisor_id


def _logged_in_app(session_factory, advisor_id: int) -> AsyncClient:
    app = FastAPI()
    app.include_router(availability.router)
    app.dependency_overrides[get_uow] = lambda: SqlAlchemyUnitOfWork(session_factory)
    app.dependency_overrides[get_clock] = lambda: NOW
    app.dependency_overrides[get_current_advisor] = lambda: {"id": advisor_id}
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def test_logged_in_advisor_gets_a_v2_membership_once(
    session_factory: async_sessionmaker[AsyncSession], v1_advisor_id: int
):
    async with _logged_in_app(session_factory, v1_advisor_id) as http:
        assert (await http.get("/availability/default")).status_code == 404
        response = await http.put("/availability/default", json=WEEKDAYS_9_TO_5)
        assert response.status_code == 204
        # a later request finds the same membership and sees the saved scheme
        assert (await http.get("/availability/default")).status_code == 200

    async with SqlAlchemyUnitOfWork(session_factory) as uow:
        await uow.set_tenant_context(None, bypass_rls=True)
        assert uow._session is not None
        counts = (
            await uow._session.execute(
                text(
                    """
                    SELECT count(DISTINCT i.id), count(DISTINCT m.id),
                           count(DISTINCT s.id), min(p.display_name)
                    FROM identities i
                    JOIN memberships m ON m.identity_id = i.id
                    JOIN subscriptions s ON s.organization_id = m.organization_id
                    JOIN advisor_profiles p ON p.membership_id = m.id
                    WHERE i.issuer = :issuer AND i.subject = :subject
                    """
                ),
                {"issuer": LEGACY_ADVISOR_ISSUER, "subject": str(v1_advisor_id)},
            )
        ).one()
    assert tuple(counts) == (1, 1, 1, "jdoe")


async def test_unknown_logged_in_advisor_is_rejected(
    session_factory: async_sessionmaker[AsyncSession],
):
    async with _logged_in_app(session_factory, 2_000_000_000) as http:
        response = await http.get("/availability/default")

    assert response.status_code == 401
