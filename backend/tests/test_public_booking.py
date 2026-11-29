# 50% or more AI-generated code
from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid7

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.exception_handlers import register_domain_exception_handlers
from app.api.v2.routers.public_booking import router as public_booking_router
from app.dependencies.uow import get_clock, get_public_booking_service
from app.domain.entities import Booking, MeetingType
from app.domain.enums import BookingStatus, MeetingMode
from app.domain.structs import BufferConfig, TimeWindow

FIXED_NOW = datetime(2026, 11, 29, 14, 0, tzinfo=UTC)
SLOT_START = FIXED_NOW + timedelta(hours=2)
SLOT_END = SLOT_START + timedelta(minutes=30)


def _make_meeting_type() -> MeetingType:
    return MeetingType(
        id=uuid7(),
        organization_id=uuid7(),
        subscription_id=uuid7(),
        advisor_membership_id=uuid7(),
        slug="corporate_introduction",
        title="Corporate Introduction",
        description="Introductory consultation",
        duration_minutes=30,
        slot_interval_minutes=30,
        buffers=BufferConfig(before_minutes=5, after_minutes=10),
        minimum_notice_minutes=60,
        max_days_in_advance=60,
        meeting_mode=MeetingMode.VIDEO,
        pre_meeting_agent_id=None,
        is_active=True,
    )


def _make_booking(
    *,
    status: BookingStatus = BookingStatus.HELD,
    start_at: datetime = SLOT_START,
    end_at: datetime = SLOT_END,
    cancelled_at: datetime | None = None,
) -> Booking:
    return Booking(
        id=uuid7(),
        organization_id=uuid7(),
        subscription_id=uuid7(),
        advisor_membership_id=uuid7(),
        booking_link_id=uuid7(),
        meeting_type_id=uuid7(),
        prospect_id=None,
        client_id=None,
        internal_meeting_id=None,
        status=status,
        slot_window=TimeWindow(start_at, end_at),
        reserved_window=TimeWindow(
            start_at - timedelta(minutes=5),
            end_at + timedelta(minutes=10),
        ),
        prospect_timezone="America/Toronto",
        meeting_topic="RRSP Review",
        prospect_notes=None,
        hold_expires_at=FIXED_NOW + timedelta(minutes=5),
        cancel_token_hash=None,
        cancelled_at=cancelled_at,
        cancellation_reason=None,
        rescheduled_from_id=None,
        idempotency_key="idem-key-12345678",
        version=1,
    )


@pytest.fixture
def booking_service() -> MagicMock:
    meeting_type = _make_meeting_type()
    slot = SimpleNamespace(
        start_at=SLOT_START,
        end_at=SLOT_END,
        duration_minutes=30,
    )
    held_booking = _make_booking(status=BookingStatus.HELD)
    confirmed_booking = _make_booking(status=BookingStatus.CONFIRMED)
    rescheduled_start = FIXED_NOW + timedelta(days=1)
    rescheduled_booking = _make_booking(
        status=BookingStatus.CONFIRMED,
        start_at=rescheduled_start,
        end_at=rescheduled_start + timedelta(minutes=30),
    )
    cancelled_booking = _make_booking(
        status=BookingStatus.CANCELLED,
        cancelled_at=FIXED_NOW,
    )

    svc = MagicMock()
    svc.get_weekly_availability = AsyncMock(
        return_value=SimpleNamespace(
            advisor_display_name="Alex Tremblay",
            meeting_type=meeting_type,
            slots=[slot],
        )
    )
    svc.get_monthly_availability = AsyncMock(
        return_value=SimpleNamespace(
            advisor_display_name="Alex Tremblay",
            meeting_type=meeting_type,
            days=[
                SimpleNamespace(
                    calendar_date=date(2026, 12, 1),
                    total_available_slots=1,
                    earliest_slot_start=SLOT_START,
                    slots=[slot],
                )
            ],
        )
    )
    svc.acquire_slot_hold = AsyncMock(return_value=held_booking)
    svc.confirm_booking = AsyncMock(
        return_value=SimpleNamespace(
            booking_id=confirmed_booking.id,
            status=confirmed_booking.status,
            start_at=confirmed_booking.slot_window.start_at,
            end_at=confirmed_booking.slot_window.end_at,
            cancelled_at=confirmed_booking.cancelled_at,
            prospect_timezone=confirmed_booking.prospect_timezone,
            meeting_topic=confirmed_booking.meeting_topic,
            cancel_token="raw-cancel-token-123456",
        )
    )
    svc.reschedule_booking = AsyncMock(return_value=rescheduled_booking)
    svc.cancel_booking = AsyncMock(return_value=cancelled_booking)
    return svc


@pytest.fixture
def client(booking_service: MagicMock) -> TestClient:
    app = FastAPI()
    register_domain_exception_handlers(app)
    app.include_router(public_booking_router)
    app.dependency_overrides[get_public_booking_service] = lambda: booking_service
    app.dependency_overrides[get_clock] = lambda: FIXED_NOW
    return TestClient(app)


def test_get_weekly_availability_delegates_to_service(
    client: TestClient, booking_service: MagicMock
) -> None:
    response = client.get(
        "/public/booking-links/demo-intro/availability/weekly",
        params={"start_date": "2026-12-01", "end_date": "2026-12-07"},
    )

    assert response.status_code == 200, response.text
    assert response.json()["advisor_display_name"] == "Alex Tremblay"
    assert response.json()["meeting_type"]["slug"] == "corporate_introduction"
    booking_service.get_weekly_availability.assert_awaited_once_with(
        public_token="demo-intro",
        start_date=date(2026, 12, 1),
        end_date=date(2026, 12, 7),
        now=FIXED_NOW,
    )


def test_get_monthly_availability_delegates_with_valid_timezone(
    client: TestClient, booking_service: MagicMock
) -> None:
    response = client.get(
        "/public/booking-links/demo-intro/availability/monthly",
        params={"year": 2026, "month": 12, "viewer_timezone": "America/Toronto"},
    )

    assert response.status_code == 200, response.text
    assert len(response.json()["days"]) == 1
    booking_service.get_monthly_availability.assert_awaited_once_with(
        public_token="demo-intro",
        year=2026,
        month=12,
        viewer_timezone="America/Toronto",
        now=FIXED_NOW,
    )


def test_get_monthly_availability_rejects_invalid_timezone(
    client: TestClient, booking_service: MagicMock
) -> None:
    response = client.get(
        "/public/booking-links/demo-intro/availability/monthly",
        params={"year": 2026, "month": 12, "viewer_timezone": "Mars/Olympus"},
    )

    assert response.status_code in (400, 422)
    booking_service.get_monthly_availability.assert_not_awaited()


def test_acquire_slot_hold_returns_201(
    client: TestClient, booking_service: MagicMock
) -> None:
    response = client.post(
        "/public/booking-links/demo-intro/holds",
        json={
            "start_at": SLOT_START.isoformat(),
            "end_at": SLOT_END.isoformat(),
            "prospect_timezone": "America/Toronto",
            "idempotency_key": "idem-key-12345678",
        },
    )

    assert response.status_code == 201, response.text
    assert response.json()["status"] == BookingStatus.HELD.value
    booking_service.acquire_slot_hold.assert_awaited_once_with(
        public_token="demo-intro",
        slot_window=TimeWindow(SLOT_START, SLOT_END),
        prospect_timezone="America/Toronto",
        idempotency_key="idem-key-12345678",
        now=FIXED_NOW,
    )


def test_confirm_booking_forwards_payload(
    client: TestClient, booking_service: MagicMock
) -> None:
    booking_id = uuid7()

    response = client.post(
        f"/public/booking-links/demo-intro/bookings/{booking_id}/confirm",
        json={
            "email": "prospect@example.ca",
            "full_name": "Claire Moreau",
            "phone": "514-555-0142",
            "company_name": "Acme Inc.",
            "meeting_topic": "RRSP Review",
            "prospect_notes": "Looking at 2027 contribution room.",
        },
    )

    assert response.status_code == 200, response.text
    assert response.json()["cancel_token"] == "raw-cancel-token-123456"
    booking_service.confirm_booking.assert_awaited_once_with(
        public_token="demo-intro",
        booking_id=booking_id,
        email="prospect@example.ca",
        full_name="Claire Moreau",
        phone="514-555-0142",
        company_name="Acme Inc.",
        meeting_topic="RRSP Review",
        prospect_notes="Looking at 2027 contribution room.",
        now=FIXED_NOW,
    )


def test_reschedule_booking_forwards_slot_window(
    client: TestClient, booking_service: MagicMock
) -> None:
    start_at = FIXED_NOW + timedelta(days=1)
    end_at = start_at + timedelta(minutes=30)

    response = client.post(
        "/public/booking-links/demo-intro/reschedule",
        json={
            "cancel_token": "raw-cancel-token-123456",
            "start_at": start_at.isoformat(),
            "end_at": end_at.isoformat(),
        },
    )

    assert response.status_code == 200, response.text
    assert response.json()["status"] == BookingStatus.CONFIRMED.value
    booking_service.reschedule_booking.assert_awaited_once_with(
        public_token="demo-intro",
        raw_cancel_token="raw-cancel-token-123456",
        new_slot_window=TimeWindow(start_at, end_at),
        now=FIXED_NOW,
    )


def test_cancel_booking_forwards_token_and_reason(
    client: TestClient, booking_service: MagicMock
) -> None:
    response = client.post(
        "/public/booking-links/cancel",
        json={
            "cancel_token": "raw-cancel-token-123456",
            "reason": "Schedule conflict",
        },
    )

    assert response.status_code == 200, response.text
    assert response.json()["status"] == BookingStatus.CANCELLED.value
    booking_service.cancel_booking.assert_awaited_once_with(
        raw_cancel_token="raw-cancel-token-123456",
        reason="Schedule conflict",
        now=FIXED_NOW,
    )
