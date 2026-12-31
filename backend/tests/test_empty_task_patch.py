# 50% or more AI-generated code
from __future__ import annotations

from uuid import uuid4

import pytest
from httpx import AsyncClient


async def _authorized_headers(client: AsyncClient) -> dict[str, str]:
    email = f"empty-task-patch-{uuid4()}@example.com"
    password = "Empty-Task-Patch-Test-Password!"
    registered = await client.post(
        "/auth/register",
        json={
            "display_name": "Task Patch Advisor",
            "email": email,
            "password": password,
        },
    )
    assert registered.status_code == 201, registered.text

    login = await client.post(
        "/auth/login", json={"email": email, "password": password}
    )
    assert login.status_code == 200, login.text
    token = login.cookies.get("orbit_v2_session")
    assert token
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "payload",
    [{}, {"expected_version": 1}],
    ids=["empty", "expected-version-only"],
)
async def test_task_update_requires_a_mutable_field(
    async_client_v2: AsyncClient,
    payload: dict[str, int],
) -> None:
    headers = await _authorized_headers(async_client_v2)
    created = await async_client_v2.post(
        "/tasks",
        headers=headers,
        json={"title": "Task to protect from empty updates"},
    )
    assert created.status_code == 201, created.text
    task_id = created.json()["id"]

    response = await async_client_v2.patch(
        f"/tasks/{task_id}",
        headers=headers,
        json=payload,
    )

    assert response.status_code == 422, response.text
    unchanged = await async_client_v2.get(f"/tasks/{task_id}", headers=headers)
    assert unchanged.status_code == 200, unchanged.text
    assert unchanged.json()["version"] == 1
