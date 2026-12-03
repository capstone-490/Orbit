from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid7

import pytest
from httpx import AsyncClient
from sqlalchemy import insert, select, text

from app.core.security.passwords import hash_password_async
from app.infrastructure.tables import (
    advisor_profiles_table,
    clients_table,
    identities_table,
    local_credentials_table,
    memberships_table,
)
from tests.conftest import IsolatedTestUnitOfWork


async def _login_cookie_header(
    http: AsyncClient, *, email: str, password: str
) -> tuple[dict[str, str], dict]:
    """Logs in an advisor, clears the shared httpx jar, and returns an isolated Cookie header."""
    resp = await http.post("/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    token = resp.cookies["orbit_v2_session"]
    http.cookies.clear()
    return {"Cookie": f"orbit_v2_session={token}"}, resp.json()


async def _register_and_login(
    http: AsyncClient,
    *,
    display_name: str,
    email: str,
    password: str = "SuperSecurePassword123!",
    organization_name: str | None = None,
) -> tuple[dict[str, str], dict]:
    payload = {"display_name": display_name, "email": email, "password": password}
    if organization_name is not None:
        payload["organization_name"] = organization_name
    reg = await http.post("/auth/register", json=payload)
    assert reg.status_code == 201, reg.text
    headers, _ = await _login_cookie_header(http, email=email, password=password)
    return headers, reg.json()


async def _seed_second_advisor_in_same_org(
    uow_factory: Callable[[], IsolatedTestUnitOfWork],
    *,
    organization_id: UUID,
    email: str,
    display_name: str,
    password: str,
) -> UUID:
    """Seeds an additional advisor membership + profile into an existing org."""
    identity_id = uuid7()
    membership_id = uuid7()
    profile_id = uuid7()
    pw_hash = await hash_password_async(password)

    async with uow_factory() as uow:
        await uow.set_tenant_context(None, bypass_rls=True, actor_type="platform")
        await uow.session.execute(
            insert(identities_table).values(
                id=identity_id,
                issuer="local",
                subject=str(identity_id),
                email=email.lower(),
                status="active",
            )
        )
        await uow.session.execute(
            insert(local_credentials_table).values(
                identity_id=identity_id,
                password_hash=pw_hash,
            )
        )

        # Lock RLS to the shared org before inserting tenant-scoped records
        await uow.set_tenant_context(
            organization_id, actor_id=membership_id, actor_type="membership"
        )
        await uow.session.execute(
            insert(memberships_table).values(
                id=membership_id,
                organization_id=organization_id,
                identity_id=identity_id,
                status="active",
            )
        )
        await uow.session.execute(
            insert(advisor_profiles_table).values(
                id=profile_id,
                organization_id=organization_id,
                membership_id=membership_id,
                display_name=display_name,
                timezone="America/Toronto",
                booking_enabled=True,
            )
        )
        await uow.commit()

    return membership_id


@pytest.mark.asyncio
async def test_db_role_enforces_rls_and_is_not_superuser(
    uow_factory: Callable[[], IsolatedTestUnitOfWork],
) -> None:
    """Verifies the test/app DB role cannot silently bypass PostgreSQL RLS."""
    async with uow_factory() as uow:
        row = (
            (
                await uow.session.execute(
                    text(
                        """
                    SELECT rolname, rolsuper, rolbypassrls
                    FROM pg_roles
                    WHERE rolname = current_user
                    """
                    )
                )
            )
            .mappings()
            .one()
        )
        assert row["rolsuper"] is False, f"Role {row['rolname']} must not be SUPERUSER"
        assert row["rolbypassrls"] is False, (
            f"Role {row['rolname']} must be NOBYPASSRLS"
        )


@pytest.mark.asyncio
async def test_cross_org_advisor_client_isolation_returns_404(
    async_client_v2: AsyncClient,
) -> None:
    headers_a, _ = await _register_and_login(
        async_client_v2,
        display_name="Advisor A",
        email="advisor.a.org1@example.com",
    )

    created = await async_client_v2.post(
        "/clients",
        json={"display_name": "Alice Org1", "email": "alice.org1@example.com"},
        headers=headers_a,
    )
    assert created.status_code == 201, created.text
    client_a_id = created.json()["id"]

    headers_b, _ = await _register_and_login(
        async_client_v2,
        display_name="Advisor B",
        email="advisor.b.org2@example.com",
        password="AnotherSecurePassword123!",
    )

    assert (await async_client_v2.get("/clients", headers=headers_b)).json() == []
    assert (
        await async_client_v2.get(f"/clients/{client_a_id}", headers=headers_b)
    ).status_code == 404
    assert (
        await async_client_v2.patch(
            f"/clients/{client_a_id}",
            json={"display_name": "Tampered"},
            headers=headers_b,
        )
    ).status_code == 404
    assert (
        await async_client_v2.delete(f"/clients/{client_a_id}", headers=headers_b)
    ).status_code == 404


@pytest.mark.asyncio
async def test_same_org_cross_advisor_client_isolation_returns_404(
    async_client_v2: AsyncClient,
    uow_factory: Callable[[], IsolatedTestUnitOfWork],
) -> None:
    # 1. Register Advisor A (provisions Organization + Default Subscription)
    headers_a, reg_a = await _register_and_login(
        async_client_v2,
        display_name="Advisor A",
        email="advisor.a.shared@example.com",
        password="SuperSecurePassword123!",
        organization_name="Shared Wealth Firm",
    )

    org_id = UUID(reg_a["organization_id"])
    sub_id = UUID(reg_a["subscription_id"])

    # 2. Seed Advisor B into the exact same organization & default subscription
    mem_b_id = await _seed_second_advisor_in_same_org(
        uow_factory,
        organization_id=org_id,
        email="advisor.b.shared@example.com",
        display_name="Advisor B",
        password="AnotherSecurePassword123!",
    )

    # 3. Log both advisors in via the real auth endpoints

    headers_b, login_b_body = await _login_cookie_header(
        async_client_v2,
        email="advisor.b.shared@example.com",
        password="AnotherSecurePassword123!",
    )

    assert UUID(login_b_body["advisor"]["organization_id"]) == org_id
    assert UUID(login_b_body["advisor"]["subscription_id"]) == sub_id
    assert UUID(login_b_body["advisor"]["membership_id"]) == mem_b_id

    # 4. Advisor A creates a client in the shared org/subscription
    created = await async_client_v2.post(
        "/clients",
        json={"display_name": "Alice SharedOrg", "email": "alice.shared@example.com"},
        headers=headers_a,
    )
    assert created.status_code == 201, created.text
    client_a_id = created.json()["id"]

    # 5. Advisor B (same org & subscription) gets empty list and 404 on GET/PATCH/DELETE
    list_b = await async_client_v2.get("/clients", headers=headers_b)
    assert list_b.status_code == 200
    assert list_b.json() == []

    assert (
        await async_client_v2.get(f"/clients/{client_a_id}", headers=headers_b)
    ).status_code == 404
    assert (
        await async_client_v2.patch(
            f"/clients/{client_a_id}",
            json={"display_name": "Unauthorized Edit"},
            headers=headers_b,
        )
    ).status_code == 404
    assert (
        await async_client_v2.delete(f"/clients/{client_a_id}", headers=headers_b)
    ).status_code == 404

    # 6. Advisor A's client remains intact
    get_a = await async_client_v2.get(f"/clients/{client_a_id}", headers=headers_a)
    assert get_a.status_code == 200
    assert get_a.json()["display_name"] == "Alice SharedOrg"


@pytest.mark.asyncio
async def test_unscoped_query_returns_zero_rows_under_rls(
    async_client_v2: AsyncClient,
    uow_factory: Callable[[], IsolatedTestUnitOfWork],
) -> None:
    """Confirms an unscoped SELECT without set_tenant_context() fails closed."""
    headers, _ = await _register_and_login(
        async_client_v2,
        display_name="RLS Check Advisor",
        email="rls.check@example.com",
        password="SuperSecurePassword123!",
    )

    created = await async_client_v2.post(
        "/clients",
        json={"display_name": "Protected Client"},
        headers=headers,
    )
    assert created.status_code == 201

    async with uow_factory() as uow:
        rows = (await uow.session.execute(select(clients_table.c.id))).all()
        assert rows == []


@pytest.mark.asyncio
@pytest.mark.parametrize("same_org", [False, True], ids=["cross_org", "same_org"])
async def test_advisor_isolation_resources_returns_404(
    async_client_v2: AsyncClient,
    uow_factory: Callable[[], IsolatedTestUnitOfWork],
    same_org: bool,
) -> None:
    suffix = "same" if same_org else "cross"
    headers_a, reg_a = await _register_and_login(
        async_client_v2,
        display_name="Advisor A",
        email=f"adv.a.{suffix}@example.com",
    )

    if same_org:
        await _seed_second_advisor_in_same_org(
            uow_factory,
            organization_id=UUID(reg_a["organization_id"]),
            email=f"adv.b.{suffix}@example.com",
            display_name="Advisor B",
            password="AnotherSecurePassword123!",
        )
        headers_b, _ = await _login_cookie_header(
            async_client_v2,
            email=f"adv.b.{suffix}@example.com",
            password="AnotherSecurePassword123!",
        )
    else:
        headers_b, _ = await _register_and_login(
            async_client_v2,
            display_name="Advisor B",
            email=f"adv.b.{suffix}@example.com",
            password="AnotherSecurePassword123!",
        )

    # 1. Advisor A creates a client, note, meeting, and follow-up task
    client_resp = await async_client_v2.post(
        "/clients",
        json={"display_name": "Alice Client", "email": f"alice.{suffix}@example.com"},
        headers=headers_a,
    )
    assert client_resp.status_code == 201, client_resp.text
    client_id = client_resp.json()["id"]

    note_resp = await async_client_v2.post(
        f"/clients/{client_id}/notes",
        json={"title": "KYC Summary", "content": "Risk tolerance moderate."},
        headers=headers_a,
    )
    assert note_resp.status_code == 201, note_resp.text
    note_id = note_resp.json()["id"]

    start_at = (datetime.now(UTC) + timedelta(days=2)).replace(microsecond=0)
    end_at = start_at + timedelta(hours=1)
    meeting_resp = await async_client_v2.post(
        "/meetings",
        json={
            "title": "Portfolio Review",
            "client_id": client_id,
            "start_at": start_at.isoformat(),
            "end_at": end_at.isoformat(),
        },
        headers=headers_a,
    )
    assert meeting_resp.status_code == 201, meeting_resp.text
    meeting_id = meeting_resp.json()["id"]

    task_resp = await async_client_v2.post(
        "/tasks",
        json={
            "title": "Send RRSP proposal",
            "task_type": "follow_up",
            "client_id": client_id,
            "meeting_id": meeting_id,
            "priority": "high",
            "onboarding_stage": "financial_plan",
            "due_at": (datetime.now(UTC) + timedelta(days=1)).isoformat(),
        },
        headers=headers_a,
    )
    assert task_resp.status_code == 201, task_resp.text
    task_id = task_resp.json()["id"]

    # 2. Advisor B sees empty collections across every list/dashboard endpoint
    assert (await async_client_v2.get("/meetings", headers=headers_b)).json() == []
    assert (await async_client_v2.get("/tasks", headers=headers_b)).json() == []
    pa_b = await async_client_v2.get("/priority-actions", headers=headers_b)
    assert pa_b.status_code == 200 and pa_b.json() == {"items": [], "total": 0}

    # 3. Advisor B gets 404 on every cross-advisor resource read, create-under-client, edit, and delete
    new_start = start_at + timedelta(hours=3)
    new_end = new_start + timedelta(hours=1)
    forbidden_calls = [
        # Notes
        async_client_v2.get(f"/clients/{client_id}/notes", headers=headers_b),
        async_client_v2.post(
            f"/clients/{client_id}/notes",
            json={"title": "Sneak", "content": "Nope"},
            headers=headers_b,
        ),
        async_client_v2.get(f"/notes/{note_id}", headers=headers_b),
        async_client_v2.patch(
            f"/notes/{note_id}", json={"title": "Tampered"}, headers=headers_b
        ),
        async_client_v2.delete(f"/notes/{note_id}", headers=headers_b),
        # Meetings & Briefing Notes
        async_client_v2.get(f"/meetings/{meeting_id}", headers=headers_b),
        async_client_v2.get(
            f"/meetings/{meeting_id}/briefing-notes", headers=headers_b
        ),
        async_client_v2.post(
            "/meetings",
            json={
                "title": "Hijack",
                "client_id": client_id,
                "start_at": new_start.isoformat(),
                "end_at": new_end.isoformat(),
            },
            headers=headers_b,
        ),
        async_client_v2.patch(
            f"/meetings/{meeting_id}/reschedule",
            json={"start_at": new_start.isoformat(), "end_at": new_end.isoformat()},
            headers=headers_b,
        ),
        async_client_v2.patch(
            f"/meetings/{meeting_id}/status",
            json={"completion_status": "cancelled"},
            headers=headers_b,
        ),
        async_client_v2.delete(f"/meetings/{meeting_id}", headers=headers_b),
        # Tasks
        async_client_v2.get(f"/tasks?client_id={client_id}", headers=headers_b),
        async_client_v2.post(
            "/tasks",
            json={"title": "Injected Task", "client_id": client_id},
            headers=headers_b,
        ),
        async_client_v2.get(f"/tasks/{task_id}", headers=headers_b),
        async_client_v2.patch(
            f"/tasks/{task_id}", json={"title": "Tampered"}, headers=headers_b
        ),
        async_client_v2.delete(f"/tasks/{task_id}", headers=headers_b),
    ]
    for call in forbidden_calls:
        resp = await call
        assert resp.status_code == 404, (
            f"Expected 404, got {resp.status_code}: {resp.text}"
        )

    # 4. Advisor A still owns and reads all records intact
    assert (
        await async_client_v2.get(
            f"/meetings/{meeting_id}/briefing-notes", headers=headers_a
        )
    ).json()[0]["id"] == note_id
    assert (await async_client_v2.get("/priority-actions", headers=headers_a)).json()[
        "total"
    ] == 1
