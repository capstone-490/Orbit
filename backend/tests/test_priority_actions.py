# 50% or more AI-generated code
from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

import app.services.tasks as tasks_module
from app.dependencies.authentication import AuthPrincipal, get_current_principal
from app.dependencies.uow import get_clock, get_uow
from app.domain.entities import AdvisorProfile
from app.domain.enums import OnboardingStage, TaskPriority, TaskStatus
from app.domain.structs import PriorityActionCandidate
from app.main import create_application
from app.services.ai_gateway import AIGateway
from app.services.ai_suggestions import get_suggestions
from app.services.priority_actions import rank_priority_actions

TZ = ZoneInfo("America/Toronto")
NOW = datetime(2026, 11, 10, 17, 0, tzinfo=UTC)  # 12:00 EST on 2026-11-10
TODAY = date(2026, 11, 10)

PRINCIPAL = AuthPrincipal(
    identity_id=UUID(int=1),
    organization_id=UUID(int=2),
    subscription_id=UUID(int=3),
    membership_id=UUID(int=4),
    email="advisor@example.com",
)


def task_uuid(n: int) -> UUID:
    return UUID(int=1000 + n)


def make_candidate(
    n: int,
    days_from_today: int,
    priority: TaskPriority = TaskPriority.MEDIUM,
    status: TaskStatus = TaskStatus.TODO,
    *,
    due_at: datetime | None = None,
    client_name: str | None = None,
    title: str | None = None,
    client_email: str | None = None,
    client_phone_number: str | None = None,
    client_address: str | None = None,
    client_occupation: str | None = None,
) -> PriorityActionCandidate:
    return PriorityActionCandidate(
        task_id=task_uuid(n),
        client_id=UUID(int=2000 + n),
        client_name=client_name or f"Client {n}",
        client_email=client_email,
        client_phone_number=client_phone_number,
        client_address=client_address,
        client_occupation=client_occupation,
        title=title or f"Follow-up {n}",
        onboarding_stage=OnboardingStage.FINANCIAL_PLAN,
        due_at=due_at or (NOW + timedelta(days=days_from_today)),
        priority=priority,
        task_status=status,
    )


class FakeChatProvider:
    name = "fake"
    model = "fake-model"

    def __init__(self, result=None, error: Exception | None = None):
        self.result = result or []
        self.error = error
        self.received: list[dict] | None = None

    def complete(
        self, messages: list[dict], timeout: float, json_mode: bool = False
    ) -> str:
        self.received = json.loads(messages[1]["content"])
        if self.error:
            raise self.error
        return json.dumps({"suggestions": self.result})


def make_gateway(
    result=None, error: Exception | None = None
) -> tuple[AIGateway, FakeChatProvider]:
    provider = FakeChatProvider(result=result, error=error)
    return AIGateway([provider], max_retries=0), provider


# --------------------------------------------------------------------------
# Ranking Rules (pure logic: basic, boundary/timezone edge, exclusions)
# --------------------------------------------------------------------------


def test_ranking_orders_urgency_then_priority_then_due_date():
    candidates = [
        make_candidate(1, 6, priority=TaskPriority.HIGH),  # high_priority
        make_candidate(2, 1),  # due_soon
        make_candidate(3, -1, priority=TaskPriority.LOW),  # overdue, low
        make_candidate(4, -5, priority=TaskPriority.MEDIUM),  # overdue, med, older
        make_candidate(5, -1, priority=TaskPriority.HIGH),  # overdue, high
        make_candidate(6, -3, priority=TaskPriority.MEDIUM),  # overdue, med, newer
    ]

    ranked = rank_priority_actions(candidates, today=TODAY, tz=TZ)

    assert [a.task_id for a in ranked] == [
        task_uuid(5),
        task_uuid(4),
        task_uuid(6),
        task_uuid(3),
        task_uuid(2),
        task_uuid(1),
    ]
    assert [a.urgency for a in ranked[:4]] == ["overdue"] * 4
    assert [a.urgency for a in ranked[4:]] == ["due_soon", "high_priority"]


def test_ranking_boundaries_and_exclusions():
    candidates = [
        make_candidate(1, -3, status=TaskStatus.COMPLETED),  # excluded
        make_candidate(2, -3, status=TaskStatus.CANCELLED),  # excluded
        make_candidate(3, 3, priority=TaskPriority.MEDIUM),  # past due_soon
        make_candidate(4, 8, priority=TaskPriority.HIGH),  # past 7d window
        make_candidate(5, 2, status=TaskStatus.IN_PROGRESS),  # due_soon edge
        make_candidate(6, 7, priority=TaskPriority.HIGH),  # high window edge
    ]

    ranked = rank_priority_actions(candidates, today=TODAY, tz=TZ)

    assert {a.task_id: a.urgency for a in ranked} == {
        task_uuid(5): "due_soon",
        task_uuid(6): "high_priority",
    }


def test_ranking_converts_utc_due_at_into_advisor_local_date():
    # 2026-11-11 02:00 UTC is still 2026-11-10 21:00 in America/Toronto -> "Due today"
    late_evening = make_candidate(1, 0, due_at=datetime(2026, 11, 11, 2, 0, tzinfo=UTC))

    ranked = rank_priority_actions([late_evening], today=TODAY, tz=TZ)

    assert len(ranked) == 1
    assert ranked[0].days_until_due == 0
    assert ranked[0].urgency_reason == "Due today"


@pytest.mark.parametrize(
    ("days", "priority", "expected"),
    [
        (-1, TaskPriority.MEDIUM, "Overdue by 1 day"),
        (-4, TaskPriority.MEDIUM, "Overdue by 4 days"),
        (0, TaskPriority.MEDIUM, "Due today"),
        (1, TaskPriority.MEDIUM, "Due tomorrow"),
        (2, TaskPriority.MEDIUM, "Due in 2 days"),
        (5, TaskPriority.HIGH, "High priority, due in 5 days"),
    ],
)
def test_ranking_explains_each_item(days: int, priority: TaskPriority, expected: str):
    ranked = rank_priority_actions(
        [make_candidate(1, days, priority)], today=TODAY, tz=TZ
    )
    assert ranked[0].urgency_reason == expected


# --------------------------------------------------------------------------
# AI Suggestion Service
# --------------------------------------------------------------------------


def sample_suggestion_inputs() -> list[dict]:
    return [
        {
            "follow_up_id": str(task_uuid(1)),
            "client_name": "Secret Client",
            "reason": "Collect KYC",
            "financial_planning_stage": "financial_plan",
            "priority": "high",
            "urgency_reason": "Overdue by 1 day",
        },
        {
            "follow_up_id": str(task_uuid(2)),
            "client_name": "Secret Client 2",
            "reason": "Send quote",
            "financial_planning_stage": "tax_education",
            "priority": "medium",
            "urgency_reason": "Due today",
        },
    ]


def test_suggestions_handles_disabled_empty_and_provider_failures():
    items = sample_suggestion_inputs()
    assert get_suggestions(items, None) == {"status": "disabled", "suggestions": []}
    unused_gw, _ = make_gateway(error=AssertionError("unused"))
    assert get_suggestions([], unused_gw) == {"status": "available", "suggestions": []}
    failing_gw, _ = make_gateway(error=TimeoutError("timeout"))
    assert get_suggestions(items, failing_gw) == {
        "status": "unavailable",
        "suggestions": [],
    }


def test_suggestions_filters_hallucinated_ids_blank_text_and_strips_pii():
    valid_id = str(task_uuid(1))
    gateway, provider = make_gateway(
        result=[
            {"follow_up_id": valid_id, "text": "  Call the client today.  "},
            {"follow_up_id": str(task_uuid(999)), "text": "Hallucinated item"},
            {"follow_up_id": str(task_uuid(2)), "text": "   "},
            "not a dict",
        ]
    )

    result = get_suggestions(sample_suggestion_inputs(), gateway)

    assert result == {
        "status": "available",
        "suggestions": [{"follow_up_id": valid_id, "text": "Call the client today."}],
    }
    assert provider.received is not None
    assert set(provider.received[0]) == {
        "follow_up_id",
        "reason",
        "financial_planning_stage",
        "priority",
        "urgency",
    }


# --------------------------------------------------------------------------
# v2 Endpoints (/api/v2/priority-actions & /suggestions)
# --------------------------------------------------------------------------


@pytest.fixture
def mock_uow() -> MagicMock:
    uow = MagicMock()
    uow.__aenter__ = AsyncMock(return_value=uow)
    uow.__aexit__ = AsyncMock(return_value=None)
    uow.set_tenant_context = AsyncMock()
    uow.advisors = MagicMock(
        get_by_membership_id=AsyncMock(
            return_value=AdvisorProfile(
                id=UUID(int=99),
                organization_id=PRINCIPAL.organization_id,
                membership_id=PRINCIPAL.membership_id,
                display_name="Advisor A",
                timezone="America/Toronto",
            )
        )
    )
    uow.tasks = MagicMock(list_priority_action_candidates=AsyncMock(return_value=[]))
    return uow


@pytest.fixture
def unauth_client(mock_uow: MagicMock):
    test_app = create_application()
    test_app.dependency_overrides[get_uow] = lambda: mock_uow
    test_app.dependency_overrides[get_clock] = lambda: NOW
    with TestClient(test_app, base_url="http://testserver/api/v2") as c:
        yield c


@pytest.fixture
def auth_client(mock_uow: MagicMock, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(tasks_module, "get_ai_gateway", lambda: None)
    test_app = create_application()
    test_app.dependency_overrides[get_uow] = lambda: mock_uow
    test_app.dependency_overrides[get_clock] = lambda: NOW
    test_app.dependency_overrides[get_current_principal] = lambda: PRINCIPAL
    with TestClient(test_app, base_url="http://testserver/api/v2") as c:
        yield c


@pytest.mark.parametrize("path", ["/priority-actions", "/priority-actions/suggestions"])
def test_endpoints_require_authentication(unauth_client: TestClient, path: str):
    assert unauth_client.get(path).status_code == 401


def test_list_priority_actions_scopes_to_advisor_and_applies_limit(
    auth_client: TestClient, mock_uow: MagicMock
):
    mock_uow.tasks.list_priority_action_candidates.return_value = [
        make_candidate(1, 1),
        make_candidate(2, -3),
        make_candidate(3, 4, priority=TaskPriority.HIGH),
    ]

    resp = auth_client.get("/priority-actions", params={"limit": 2})

    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 3
    assert [item["task_id"] for item in body["items"]] == [
        str(task_uuid(2)),
        str(task_uuid(1)),
    ]
    assert body["items"][0]["urgency"] == "overdue"
    assert body["items"][0]["urgency_reason"] == "Overdue by 3 days"
    mock_uow.set_tenant_context.assert_awaited_once_with(
        PRINCIPAL.organization_id,
        actor_id=PRINCIPAL.membership_id,
        actor_type="membership",
    )


@pytest.mark.parametrize(
    "params",
    [{"limit": 0}, {"limit": 51}, {"limit": "abc"}, {"user_timezone": "Mars/Olympus"}],
    ids=["limit_zero", "limit_too_high", "limit_non_int", "invalid_tz"],
)
def test_list_priority_actions_rejects_invalid_query_params(
    auth_client: TestClient, mock_uow: MagicMock, params: dict
):
    resp = auth_client.get("/priority-actions", params=params)
    assert resp.status_code == 422
    mock_uow.tasks.list_priority_action_candidates.assert_not_awaited()


@pytest.mark.parametrize(
    ("gateway", "expected"),
    [
        (None, {"status": "disabled", "suggestions": []}),
        (
            make_gateway(error=RuntimeError("AI down"))[0],
            {"status": "unavailable", "suggestions": []},
        ),
        (
            make_gateway(
                result=[{"follow_up_id": str(task_uuid(1)), "text": "Call today."}]
            )[0],
            {
                "status": "available",
                "suggestions": [
                    {"follow_up_id": str(task_uuid(1)), "text": "Call today."}
                ],
            },
        ),
    ],
    ids=["disabled", "ai_failure", "available"],
)
def test_suggestions_endpoint_outcomes(
    auth_client: TestClient,
    mock_uow: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
    gateway: AIGateway | None,
    expected: dict,
):
    mock_uow.tasks.list_priority_action_candidates.return_value = [
        make_candidate(1, -1)
    ]
    monkeypatch.setattr(tasks_module, "get_ai_gateway", lambda: gateway)

    resp = auth_client.get("/priority-actions/suggestions")

    assert resp.status_code == 200
    assert resp.json() == expected


def test_suggestions_drop_unknown_placeholders():
    valid_id = str(task_uuid(1))
    gateway, _ = make_gateway(
        result=[
            {
                "follow_up_id": valid_id,
                "text": "Call [NAME_deadbeef12345678_99] about the account.",
            }
        ]
    )
    result = get_suggestions(sample_suggestion_inputs(), gateway)
    assert result == {"status": "available", "suggestions": []}


def test_priority_actions_excludes_additional_client_pii(
    auth_client: TestClient, mock_uow: MagicMock
):
    candidate = make_candidate(
        1,
        -1,
        client_name="Alice Smith",
        client_email="alice@example.com",
        client_phone_number="514-555-1234",
        client_address="123 Main Street",
    )
    mock_uow.tasks.list_priority_action_candidates.return_value = [candidate]

    resp = auth_client.get("/priority-actions")
    assert resp.status_code == 200
    item = resp.json()["items"][0]
    for field, value in (
        ("client_email", candidate.client_email),
        ("client_phone_number", candidate.client_phone_number),
        ("client_address", candidate.client_address),
    ):
        assert field not in item
        assert value is not None and value not in resp.text
    assert item["client_name"] == "Alice Smith"


def test_suggestions_endpoint_masks_and_restores_pii(
    auth_client: TestClient,
    mock_uow: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
):
    raw_reason = (
        "Contact Alice Smith at alice@example.com or 514-555-1234 at 123 Main Street."
    )
    candidate = make_candidate(
        1,
        -1,
        client_name="Alice Smith",
        client_email="alice@example.com",
        client_phone_number="514-555-1234",
        client_address="123 Main Street",
        title=raw_reason,
    )
    mock_uow.tasks.list_priority_action_candidates.return_value = [candidate]

    class EchoChatProvider:
        name = "echo"
        model = "echo-model"

        def complete(
            self, messages: list[dict], timeout: float, json_mode: bool = False
        ) -> str:
            items = json.loads(messages[1]["content"])
            payload = repr(items)
            for secret in (
                "Alice Smith",
                "alice@example.com",
                "514-555-1234",
                "123 Main Street",
            ):
                assert secret not in payload
            assert items[0]["follow_up_id"] == str(task_uuid(1))
            return json.dumps(
                {
                    "suggestions": [
                        {
                            "follow_up_id": items[0]["follow_up_id"],
                            "text": items[0]["reason"],
                        }
                    ]
                }
            )

    monkeypatch.setattr(
        tasks_module,
        "get_ai_gateway",
        lambda: AIGateway([EchoChatProvider()], max_retries=0),
    )

    resp = auth_client.get("/priority-actions/suggestions")
    assert resp.status_code == 200
    assert resp.json() == {
        "status": "available",
        "suggestions": [
            {
                "follow_up_id": str(task_uuid(1)),
                "text": raw_reason,
            }
        ],
    }


def test_suggestions_endpoint_protects_outgoing_client_pii(
    mock_db,
    client,
    monkeypatch,
    privacy_clients,
    captured_ai_requests,
):
    synthetic_client = privacy_clients[0]
    follow_up = make_follow_up(1, -1)

    follow_up.update(
        {
            "client_name": synthetic_client["name"],
            "client_email": synthetic_client["email"],
            "client_phone_number": synthetic_client["phone_number"],
            "client_address": synthetic_client["address"],
            "client_occupation": synthetic_client["occupation"],
            "reason": (
                f"Contact {synthetic_client['name']} "
                f"at {synthetic_client['email']} "
                f"or {synthetic_client['phone_number']} "
                f"at {synthetic_client['address']} "
                f"regarding their work as an "
                f"{synthetic_client['occupation']}."
            ),
        }
    )

    mock_db.fetchall.return_value = [follow_up]

    gateway = AIGateway(
        providers=[
            OllamaProvider(
                base_url="http://ai.test",
                model="test-model",
            )
        ],
        max_retries=0,
    )

    monkeypatch.setattr(
        priority_actions,
        "get_ai_gateway",
        lambda: gateway,
    )

    response = client.get("/priority-actions/suggestions")

    assert response.status_code == 200
    assert response.json()["status"] == "available"

    query, _ = mock_db.execute.call_args.args
    assert "c.occupation AS client_occupation" in query

    assert len(captured_ai_requests) == 1

    for request in captured_ai_requests:
        assert_no_pii(request, privacy_clients)
