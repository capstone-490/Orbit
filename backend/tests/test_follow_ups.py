# 50% or more AI-generated code
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient


async def _register_advisor(
    client: AsyncClient, *, name: str = "Follow-Up Advisor"
) -> dict[str, str]:
    unique = uuid4().hex
    email = f"follow-up-{unique}@example.com"
    password = "FollowUp-Test-Password-2026!"
    registered = await client.post(
        "/auth/register",
        json={"display_name": name, "email": email, "password": password},
    )
    assert registered.status_code == 201, registered.text

    login = await client.post(
        "/auth/login", json={"email": email, "password": password}
    )
    assert login.status_code == 200, login.text
    token = login.cookies.get("orbit_v2_session")
    assert token
    return {"Authorization": f"Bearer {token}"}


async def _create_client(
    client: AsyncClient, headers: dict[str, str], *, name: str = "E2E Client"
) -> UUID:
    response = await client.post(
        "/clients",
        headers=headers,
        json={"display_name": f"{name} {uuid4().hex[:8]}", "email": None},
    )
    assert response.status_code == 201, response.text
    return UUID(response.json()["id"])


def _follow_up_payload(
    client_id: UUID,
    *,
    title: str = "Review investment proposal",
    due_at: datetime | None = None,
) -> dict:
    return {
        "title": title,
        "task_type": "follow_up",
        "category": "follow_ups",
        "client_id": str(client_id),
        "onboarding_stage": "financial_plan",
        "due_at": (due_at or datetime.now(UTC) + timedelta(days=5)).isoformat(),
        "priority": "high",
        "task_status": "todo",
    }


@pytest.mark.asyncio
async def test_create_follow_up_returns_v2_task(
    async_client_v2: AsyncClient,
) -> None:
    headers = await _register_advisor(async_client_v2)
    client_id = await _create_client(async_client_v2, headers)

    response = await async_client_v2.post(
        "/tasks", headers=headers, json=_follow_up_payload(client_id)
    )

    assert response.status_code == 201, response.text
    task = response.json()
    assert UUID(task["id"])
    assert task["client_id"] == str(client_id)
    assert task["task_type"] == "follow_up"
    assert task["category"] == "follow_ups"
    assert task["title"] == "Review investment proposal"
    assert task["onboarding_stage"] == "financial_plan"
    assert task["priority"] == "high"
    assert task["task_status"] == "todo"
    assert task["version"] == 1

    listed = await async_client_v2.get(
        "/tasks", headers=headers, params={"task_type": "follow_up"}
    )
    assert listed.status_code == 200, listed.text
    assert [item["id"] for item in listed.json()] == [task["id"]]


@pytest.mark.asyncio
async def test_create_follow_up_requires_advisor_client_access(
    async_client_v2: AsyncClient,
) -> None:
    advisor_headers = await _register_advisor(async_client_v2, name="Owner")
    other_headers = await _register_advisor(async_client_v2, name="Other")
    client_id = await _create_client(async_client_v2, advisor_headers)

    response = await async_client_v2.post(
        "/tasks", headers=other_headers, json=_follow_up_payload(client_id)
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Client not found."


@pytest.mark.asyncio
async def test_task_list_and_get_are_scoped_to_advisor(
    async_client_v2: AsyncClient,
) -> None:
    owner_headers = await _register_advisor(async_client_v2, name="Owner")
    other_headers = await _register_advisor(async_client_v2, name="Other")
    client_id = await _create_client(async_client_v2, owner_headers)
    created = await async_client_v2.post(
        "/tasks", headers=owner_headers, json=_follow_up_payload(client_id)
    )
    assert created.status_code == 201, created.text
    task_id = created.json()["id"]

    other_list = await async_client_v2.get("/tasks", headers=other_headers)
    assert other_list.status_code == 200, other_list.text
    assert other_list.json() == []

    hidden = await async_client_v2.get(f"/tasks/{task_id}", headers=other_headers)
    assert hidden.status_code == 404
    assert hidden.json()["detail"] == "Task not found."


@pytest.mark.asyncio
async def test_update_follow_up_status_and_discussion_description(
    async_client_v2: AsyncClient,
) -> None:
    headers = await _register_advisor(async_client_v2)
    client_id = await _create_client(async_client_v2, headers)
    created = await async_client_v2.post(
        "/tasks", headers=headers, json=_follow_up_payload(client_id)
    )
    assert created.status_code == 201, created.text
    task = created.json()

    response = await async_client_v2.patch(
        f"/tasks/{task['id']}",
        headers=headers,
        json={
            "task_status": "completed",
            "description": " Discussed next steps. ",
            "expected_version": task["version"],
        },
    )

    assert response.status_code == 200, response.text
    updated = response.json()
    assert updated["task_status"] == "completed"
    assert updated["description"] == "Discussed next steps."
    assert updated["completed_at"]
    assert updated["version"] == task["version"] + 1

    fetched = await async_client_v2.get(f"/tasks/{task['id']}", headers=headers)
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["description"] == "Discussed next steps."


@pytest.mark.asyncio
async def test_update_follow_up_accepts_empty_discussion_description(
    async_client_v2: AsyncClient,
) -> None:
    headers = await _register_advisor(async_client_v2)
    client_id = await _create_client(async_client_v2, headers)
    created = await async_client_v2.post(
        "/tasks", headers=headers, json=_follow_up_payload(client_id)
    )
    assert created.status_code == 201, created.text

    response = await async_client_v2.patch(
        f"/tasks/{created.json()['id']}",
        headers=headers,
        json={"description": "   "},
    )

    assert response.status_code == 200, response.text
    assert response.json()["description"] == ""


@pytest.mark.asyncio
async def test_update_follow_up_rejects_empty_or_immutable_fields(
    async_client_v2: AsyncClient,
) -> None:
    headers = await _register_advisor(async_client_v2)
    client_id = await _create_client(async_client_v2, headers)
    created = await async_client_v2.post(
        "/tasks", headers=headers, json=_follow_up_payload(client_id)
    )
    assert created.status_code == 201, created.text
    task_id = created.json()["id"]

    empty = await async_client_v2.patch(f"/tasks/{task_id}", headers=headers, json={})
    assert empty.status_code == 422

    changed_client = await async_client_v2.patch(
        f"/tasks/{task_id}",
        headers=headers,
        json={"client_id": str(client_id)},
    )
    assert changed_client.status_code == 422
    assert changed_client.json()["detail"][0]["type"] == "extra_forbidden"

    for field in ("priority", "task_status", "title"):
        response = await async_client_v2.patch(
            f"/tasks/{task_id}", headers=headers, json={field: None}
        )
        assert response.status_code == 422


@pytest.mark.asyncio
async def test_update_follow_up_returns_not_found_for_missing_task(
    async_client_v2: AsyncClient,
) -> None:
    headers = await _register_advisor(async_client_v2)

    response = await async_client_v2.patch(
        f"/tasks/{uuid4()}",
        headers=headers,
        json={"description": "No record"},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Task not found."


@pytest.mark.asyncio
async def test_create_follow_up_validates_required_and_enum_fields(
    async_client_v2: AsyncClient,
) -> None:
    headers = await _register_advisor(async_client_v2)
    client_id = await _create_client(async_client_v2, headers)

    for payload in (
        {"title": "Incomplete follow-up", "task_type": "follow_up"},
        {
            **_follow_up_payload(client_id),
            "title": " ",
        },
        {
            **_follow_up_payload(client_id),
            "onboarding_stage": "unknown",
        },
        {
            **_follow_up_payload(client_id),
            "due_at": "not-a-date",
        },
    ):
        response = await async_client_v2.post(
            "/tasks", headers=headers, json=payload
        )
        assert response.status_code == 422, response.text


@pytest.mark.asyncio
async def test_list_tasks_validates_timezone_and_serializes_urgency(
    async_client_v2: AsyncClient,
) -> None:
    headers = await _register_advisor(async_client_v2)
    client_id = await _create_client(async_client_v2, headers)
    created = await async_client_v2.post(
        "/tasks",
        headers=headers,
        json=_follow_up_payload(
            client_id, due_at=datetime.now(UTC) + timedelta(hours=12)
        ),
    )
    assert created.status_code == 201, created.text

    listed = await async_client_v2.get(
        "/tasks",
        headers=headers,
        params={"task_type": "follow_up", "user_timezone": "UTC"},
    )
    assert listed.status_code == 200, listed.text
    assert listed.json()[0]["urgency_state"] == "DUE_NOW"
    assert listed.json()[0]["urgency_color"] == "Red"

    invalid_timezone = await async_client_v2.get(
        "/tasks", headers=headers, params={"user_timezone": "Invalid/Timezone"}
    )
    assert invalid_timezone.status_code == 422
