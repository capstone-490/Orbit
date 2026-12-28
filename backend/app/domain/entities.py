# Below 50% AI-generated code
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from uuid import UUID, uuid7

from app.domain.enums import (
    BookingStatus,
    CalendarConnectionStatus,
    CalendarProvider,
    CashFlowFrequency,
    ClientStatus,
    FinancialSnapshotStatus,
    GoalDuration,
    GoalStatus,
    IdentityStatus,
    MeetingCompletionStatus,
    MeetingMode,
    OnboardingStage,
    ProtectionNeedType,
    RecordStatus,
    RiskTolerance,
    TaskCategory,
    TaskPriority,
    TaskStatus,
    TaskType,
)
from app.domain.exceptions import (
    BookingLinkInvalidError,
    HoldExpiredError,
    InvalidCancellationTokenError,
    InvalidSlotSelectionError,
    InvalidStateTransitionError,
    InvalidTimeWindowError,
    SnapshotFinalizedError,
    ValidationDomainError,
)
from app.domain.structs import BufferConfig, TimeWindow

MAX_FINANCIAL_ITEM_DESCRIPTION_LEN = 120


def _validate_item_description(raw: str, label: str) -> str:
    clean = raw.strip()
    if not clean:
        raise ValidationDomainError(f"{label} description cannot be blank.")
    if len(clean) > MAX_FINANCIAL_ITEM_DESCRIPTION_LEN:
        raise ValidationDomainError(
            f"{label} description cannot exceed {MAX_FINANCIAL_ITEM_DESCRIPTION_LEN} characters."
        )
    return clean


@dataclass(slots=True)
class Identity:
    id: UUID
    issuer: str
    subject: str
    email: str | None = None
    status: IdentityStatus = IdentityStatus.ACTIVE
    is_platform_operator: bool = False
    created_at: datetime | None = None
    updated_at: datetime | None = None
    deleted_at: datetime | None = None


@dataclass(slots=True)
class AdvisorProfile:
    id: UUID
    organization_id: UUID
    membership_id: UUID
    display_name: str
    license_number: str | None = None
    jurisdictions: tuple[str, ...] = ()
    supervisory_membership_id: UUID | None = None
    timezone: str = "America/Toronto"
    booking_enabled: bool = True
    created_at: datetime | None = None
    updated_at: datetime | None = None

    def __post_init__(self) -> None:
        self.display_name = self.display_name.strip()
        if not self.display_name:
            raise ValidationDomainError("Advisor display_name cannot be empty.")


@dataclass(frozen=True, slots=True)
class AuthzTupleSpec:
    """Represents a single OpenFGA relationship tuple for outbox + projection sync."""

    user_key: str
    relation: str
    object_key: str
    condition_name: str | None = None
    condition_context: dict[str, object] | None = None

    @property
    def tuple_key(self) -> str:
        return f"{self.user_key}#{self.relation}@{self.object_key}"

    def to_payload(self) -> dict[str, object]:
        data: dict[str, object] = {
            "user": self.user_key,
            "relation": self.relation,
            "object": self.object_key,
        }
        if self.condition_name is not None:
            data["condition"] = {
                "name": self.condition_name,
                "context": self.condition_context or {},
            }
        return data


@dataclass(frozen=True, slots=True)
class AdvisorSessionRecord:
    """Resolved login/me projection across identities + memberships + default subscription."""

    identity_id: UUID
    organization_id: UUID
    subscription_id: UUID
    membership_id: UUID
    advisor_profile_id: UUID
    email: str
    display_name: str
    timezone: str
    password_hash: str | None = None


@dataclass(slots=True)
class AvailabilityRule:
    "Store weekly hours of an advisor."

    id: UUID
    organization_id: UUID
    advisor_membership_id: UUID
    day_of_week: int  # 0 = Sunday .. 6 = Saturday
    start_time: time
    end_time: time
    timezone: str  # IANA timezone string, e.g. "America/New_York"
    is_active: bool = True
    valid_from: date = field(default_factory=date.today)
    valid_until: date | None = None

    def __post_init__(self) -> None:
        # make sure the day number is within the allowed range
        if not (0 <= self.day_of_week <= 6):
            raise ValidationDomainError(
                "Invalid day_of_week: must be between 0 (Sunday) and 6 (Saturday)."
            )
        # end time after start time
        if self.end_time <= self.start_time:
            raise InvalidTimeWindowError("end_time must be strictly after start_time.")
        # dont allow the rule to expire before it even starts
        if self.valid_until is not None and self.valid_until < self.valid_from:
            raise ValidationDomainError(
                "valid_until cannot be earlier than valid_from."
            )


@dataclass(slots=True)
class AvailabilityOverride:
    """Stores advisor custom ovverides to availability for a date."""

    id: UUID
    organization_id: UUID
    advisor_membership_id: UUID
    override_date: date
    is_available: bool = False
    custom_window: TimeWindow | None = None
    reason: str | None = None

    def __post_init__(self) -> None:
        # if marked available, a custom time range must be provided
        if self.is_available is True and self.custom_window is None:
            raise ValidationDomainError(
                "An available override must specify a custom_window."
            )


@dataclass(slots=True)
class Booking:
    """Describes an appointment."""

    id: UUID
    organization_id: UUID
    subscription_id: UUID
    advisor_membership_id: UUID
    booking_link_id: UUID
    meeting_type_id: UUID
    status: BookingStatus
    slot_window: TimeWindow
    reserved_window: TimeWindow
    prospect_timezone: str
    idempotency_key: str
    prospect_id: UUID | None = None
    client_id: UUID | None = None
    internal_meeting_id: UUID | None = None
    meeting_topic: str | None = None
    prospect_notes: str | None = None
    hold_expires_at: datetime | None = None
    cancel_token_hash: str | None = None
    cancelled_at: datetime | None = None
    cancellation_reason: str | None = None
    rescheduled_from_id: UUID | None = None
    version: int = 1

    @property
    def booking_id(self) -> UUID:
        return self.id

    @property
    def start_at(self) -> datetime:
        return self.slot_window.start_at

    @property
    def end_at(self) -> datetime:
        return self.slot_window.end_at

    @classmethod
    def create_hold(
        cls,
        *,
        booking_link: PublicBookingLink,
        meeting_type: MeetingType,
        slot_window: TimeWindow,
        prospect_timezone: str,
        idempotency_key: str,
        now: datetime,
    ) -> Booking:
        # check the link and requested meeting time are valid
        booking_link.validate_usable(now)
        meeting_type.validate_requested_slot(slot_window, now)

        # expand the slot to include buffer time
        reserved_window = meeting_type.buffers.expand(slot_window)
        # set the temporary booking hold expiration time
        hold_expires_at = now + timedelta(seconds=booking_link.hold_ttl_seconds)
        # create a new booking with a held status
        return cls(
            id=uuid7(),
            organization_id=booking_link.organization_id,
            subscription_id=booking_link.subscription_id,
            advisor_membership_id=meeting_type.advisor_membership_id,
            booking_link_id=booking_link.id,
            meeting_type_id=meeting_type.id,
            status=BookingStatus.HELD,
            slot_window=slot_window,
            reserved_window=reserved_window,
            prospect_timezone=prospect_timezone,
            idempotency_key=idempotency_key,
            hold_expires_at=hold_expires_at,
            version=1,
        )

    def confirm(
        self,
        *,
        prospect_id: UUID | None = None,
        client_id: UUID | None = None,
        internal_meeting_id: UUID | None = None,
        cancel_token_hash: str,
        meeting_topic: str | None = None,
        prospect_notes: str | None = None,
        now: datetime,
    ) -> None:
        # only holds can be confirmed
        if self.status != BookingStatus.HELD:
            raise HoldExpiredError("Unable to confirm booking, status is not HELD.")
        if self.hold_expires_at is None or self.hold_expires_at <= now:
            self.status = BookingStatus.EXPIRED
            raise HoldExpiredError("Hold has expired.")

        # require a token hash so the booking can be cancelled later
        if not cancel_token_hash:
            raise ValidationDomainError(
                "cancel_token_hash is required to confirm a booking."
            )
        # link the booking to a prospect or existing client
        if prospect_id is None and client_id is None:
            raise ValidationDomainError(
                "A confirmed booking requires at least a prospect_id or client_id."
            )

        # transition to confirmed
        self.status = BookingStatus.CONFIRMED
        self.hold_expires_at = None
        self.prospect_id = prospect_id
        self.client_id = client_id
        if internal_meeting_id is not None:
            self.internal_meeting_id = internal_meeting_id
        self.cancel_token_hash = cancel_token_hash
        self.meeting_topic = meeting_topic
        self.prospect_notes = prospect_notes

        # increase version whenever the booking changes
        self.version += 1

    def cancel(
        self,
        *,
        reason: str | None,
        now: datetime,
    ) -> None:
        # cannot cancel something already cancelled or expired
        if self.status in (BookingStatus.CANCELLED, BookingStatus.EXPIRED):
            raise InvalidCancellationTokenError(
                "Booking is already cancelled or expired."
            )
        self.status = BookingStatus.CANCELLED
        self.hold_expires_at = None
        self.cancelled_at = now
        self.cancellation_reason = reason
        self.version += 1

    def reschedule(
        self,
        *,
        new_slot_window: TimeWindow,
        meeting_type: MeetingType,
        now: datetime,
    ) -> None:

        # only confirmed bookings can be moved to another time
        if self.status != BookingStatus.CONFIRMED:
            raise InvalidCancellationTokenError(
                "Only confirmed bookings can be rescheduled."
            )
        meeting_type.validate_requested_slot(new_slot_window, now)
        self.slot_window = new_slot_window
        self.reserved_window = meeting_type.buffers.expand(new_slot_window)
        self.version += 1


@dataclass(slots=True)
class Client:
    """Describes an advisor client."""

    id: UUID
    organization_id: UUID
    subscription_id: UUID
    display_name: str
    email: str | None = None
    phone: str | None = None
    address: str | None = None
    date_of_birth: date | None = None
    occupation: str | None = None
    onboarding_stage: OnboardingStage | None = None
    primary_advisor_membership_id: UUID | None = None
    last_contacted_at: datetime | None = None
    status: ClientStatus = ClientStatus.ACTIVE
    created_at: datetime | None = None
    updated_at: datetime | None = None
    deleted_at: datetime | None = None

    @property
    def age(self) -> int | None:
        return self.calculate_age()

    def __post_init__(self) -> None:
        self.display_name = self.display_name.strip()
        if not self.display_name:
            raise ValidationDomainError("Client display_name cannot be empty.")
        if self.email is not None:
            self.email = self.email.strip().lower() or None
        if self.date_of_birth is not None and (
            self.date_of_birth < date(1900, 1, 1)
            or self.date_of_birth > date.today() + timedelta(days=1)
        ):
            raise ValidationDomainError(
                "Client date_of_birth must be between 1900-01-01 and today."
            )
        if (self.status == ClientStatus.DELETED) != (self.deleted_at is not None):
            raise ValidationDomainError(
                "Client status='deleted' requires deleted_at timestamp (and vice versa)."
            )

    def calculate_age(self, today: date | None = None) -> int | None:
        if self.date_of_birth is None:
            return None
        ref_date = today or date.today()

        # subtract birth year from current year
        # then check if the birthday already happened this year
        return (
            ref_date.year
            - self.date_of_birth.year
            - (
                (ref_date.month, ref_date.day)
                < (self.date_of_birth.month, self.date_of_birth.day)
            )
        )

    def soft_delete(self, *, now: datetime) -> None:
        # mark as deleted without removing the client record
        self.status = ClientStatus.DELETED
        self.deleted_at = now


@dataclass(slots=True)
class MeetingType:
    """Store the settings for a type of meeting that can be booked"""

    id: UUID
    organization_id: UUID
    subscription_id: UUID
    advisor_membership_id: UUID
    slug: str
    title: str
    description: str | None
    duration_minutes: int
    slot_interval_minutes: int
    buffers: BufferConfig
    minimum_notice_minutes: int
    max_days_in_advance: int
    meeting_mode: MeetingMode
    pre_meeting_agent_id: UUID | None = None
    is_active: bool = True

    def validate_requested_slot(
        self,
        slot: TimeWindow,
        now: datetime,
    ) -> None:

        # check slot matches this meetings duration
        if self.duration_minutes != slot.duration_minutes:
            raise InvalidSlotSelectionError(
                "Meeting type does not fit within slot.duration_minutes."
            )

        # calculate the earliest time someone is allowed to book
        earliest_allowed_start = now + timedelta(minutes=self.minimum_notice_minutes)
        if slot.start_at < earliest_allowed_start:
            raise InvalidSlotSelectionError(
                "Slot violates minimum advance notice requirement."
            )

        # calculate the furthest date someone can book ahead
        latest_allowed_start = now + timedelta(days=self.max_days_in_advance)
        if slot.start_at > latest_allowed_start:
            raise InvalidSlotSelectionError(
                "Slot exceeds maximum advance booking window."
            )


@dataclass(slots=True)
class PublicBookingLink:
    """Store the info needed to let someone book through a public link"""

    id: UUID
    organization_id: UUID
    subscription_id: UUID
    organizer_membership_id: UUID
    advisor_membership_id: UUID | None
    meeting_type_id: UUID | None
    public_token: str
    title: str
    is_active: bool
    expires_at: datetime
    hold_ttl_seconds: int = 300

    def validate_usable(self, now: datetime) -> None:
        if not self.is_active or self.expires_at <= now:
            raise BookingLinkInvalidError("Booking link is invalid or has expired.")

        # a booking link needs an advisor and meeting type
        if self.advisor_membership_id is None or self.meeting_type_id is None:
            raise BookingLinkInvalidError(
                "Booking link requires an advisor and meeting type."
            )


@dataclass(slots=True)
class Note:
    id: UUID
    organization_id: UUID
    subscription_id: UUID
    client_id: UUID
    title: str
    content: str
    author_membership_id: UUID | None = None
    author_agent_id: UUID | None = None
    version: int = 1
    created_at: datetime | None = None
    updated_at: datetime | None = None
    deleted_at: datetime | None = None

    def __post_init__(self) -> None:
        self.title = self.title.strip()
        self.content = self.content.strip()
        if not self.title:
            raise ValidationDomainError("Note title cannot be empty.")
        if not self.content:
            raise ValidationDomainError("Note content cannot be empty.")
        if (self.author_membership_id is None) == (self.author_agent_id is None):
            raise ValidationDomainError(
                "Note must have exactly one author (membership or agent)."
            )

    def soft_delete(self, *, now: datetime) -> None:
        self.deleted_at = now


@dataclass(frozen=True, slots=True)
class NoteHistoryEntry:
    id: UUID
    organization_id: UUID
    subscription_id: UUID
    note_id: UUID
    version_number: int
    title: str
    content: str
    edited_by_membership_id: UUID | None
    edited_by_agent_id: UUID | None
    version_updated_at: datetime
    archived_at: datetime


@dataclass(slots=True)
class ClientPresentation:
    slug: str
    name: str
    stage: str
    deck_url: str | None
    status: str
    completed_at: datetime | None
    updated_at: datetime | None


@dataclass(slots=True)
class Meeting:
    id: UUID
    organization_id: UUID
    subscription_id: UUID
    title: str
    scheduled_window: TimeWindow
    advisor_membership_id: UUID | None = None
    meeting_type_id: UUID | None = None
    folder_id: UUID | None = None
    client_id: UUID | None = None
    category: str | None = None
    agenda: str | None = None
    meeting_mode: MeetingMode = MeetingMode.VIDEO
    location_or_platform: str | None = None
    meeting_url: str | None = None
    meeting_code: str | None = None
    external_calendar_id: str | None = None
    external_event_id: str | None = None
    is_busy: bool = True
    organizer_membership_id: UUID | None = None
    organizer_agent_id: UUID | None = None
    attendee_membership_ids: tuple[UUID, ...] = ()
    completion_status: MeetingCompletionStatus = MeetingCompletionStatus.SCHEDULED
    created_at: datetime | None = None
    updated_at: datetime | None = None
    deleted_at: datetime | None = None

    @property
    def scheduled_at(self) -> datetime:
        return self.scheduled_window.start_at

    @property
    def ends_at(self) -> datetime:
        return self.scheduled_window.end_at

    @property
    def duration_minutes(self) -> int:
        return self.scheduled_window.duration_minutes

    def __post_init__(self) -> None:
        self.title = self.title.strip()
        if not self.title:
            raise ValidationDomainError("Meeting title cannot be empty.")
        if self.scheduled_window.duration_minutes > 24 * 60:
            raise ValidationDomainError("Meeting duration cannot exceed 24 hours.")
        if (self.organizer_membership_id is None) == (self.organizer_agent_id is None):
            raise ValidationDomainError(
                "Meeting must have exactly one organizer (membership or agent)."
            )
        if self.completion_status == MeetingCompletionStatus.CANCELLED and self.is_busy:
            raise ValidationDomainError("Cancelled meetings cannot be marked busy.")

    def reschedule(self, *, new_window: TimeWindow, now: datetime) -> None:
        if self.completion_status not in (
            MeetingCompletionStatus.SCHEDULED,
            MeetingCompletionStatus.RESCHEDULED,
        ):
            raise InvalidStateTransitionError(
                "Only scheduled or rescheduled meetings can be rescheduled."
            )
        if new_window.start_at <= now:
            raise ValidationDomainError(
                "Rescheduled meeting start must be in the future."
            )
        self.scheduled_window = new_window
        self.completion_status = MeetingCompletionStatus.RESCHEDULED

    def cancel(self) -> None:
        if self.completion_status == MeetingCompletionStatus.CANCELLED:
            raise InvalidStateTransitionError("Meeting is already cancelled.")
        self.completion_status = MeetingCompletionStatus.CANCELLED
        self.is_busy = False

    def soft_delete(self, *, now: datetime) -> None:
        self.is_busy = False
        self.deleted_at = now


@dataclass(slots=True)
class Task:
    id: UUID
    organization_id: UUID
    subscription_id: UUID
    title: str
    advisor_membership_id: UUID | None = None
    folder_id: UUID | None = None
    client_id: UUID | None = None
    meeting_id: UUID | None = None
    task_type: TaskType = TaskType.GENERAL
    category: TaskCategory = TaskCategory.PRESENTATIONS
    description: str | None = None
    priority: TaskPriority = TaskPriority.MEDIUM
    onboarding_stage: OnboardingStage | None = None
    due_at: datetime | None = None
    assignee_membership_id: UUID | None = None
    assignee_agent_id: UUID | None = None
    assigned_at: datetime | None = None
    completed_at: datetime | None = None
    last_error: str | None = None
    task_status: TaskStatus = TaskStatus.TODO
    version: int = 1
    created_at: datetime | None = None
    updated_at: datetime | None = None
    deleted_at: datetime | None = None

    def __post_init__(self) -> None:
        self.title = self.title.strip()
        if not self.title:
            raise ValidationDomainError("Task title cannot be empty.")
        if (
            self.assignee_membership_id is not None
            and self.assignee_agent_id is not None
        ):
            raise ValidationDomainError(
                "Task cannot have both a human and agent assignee."
            )
        if self.task_type == TaskType.FOLLOW_UP and (
            self.advisor_membership_id is None
            or self.client_id is None
            or self.onboarding_stage is None
            or self.due_at is None
        ):
            raise ValidationDomainError(
                "Follow-up tasks require advisor_membership_id, client_id, onboarding_stage, and due_at."
            )
        if (self.task_status == TaskStatus.COMPLETED) != (
            self.completed_at is not None
        ):
            raise ValidationDomainError(
                "completed_at must be set if and only if task_status is 'completed'."
            )

    def transition_status(self, new_status: TaskStatus, *, now: datetime) -> None:
        self.task_status = new_status
        self.completed_at = now if new_status == TaskStatus.COMPLETED else None

    def soft_delete(self, *, now: datetime) -> None:
        self.deleted_at = now


@dataclass(slots=True)
class ExternalCalendarConnection:
    id: UUID
    organization_id: UUID
    advisor_membership_id: UUID
    provider: CalendarProvider
    credentials_ciphertext: str
    external_calendar_id: str | None = None
    status: CalendarConnectionStatus = CalendarConnectionStatus.ACTIVE
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass(slots=True)
class ClientProtectionNeed:
    id: UUID
    organization_id: UUID
    subscription_id: UUID
    client_id: UUID
    need_type: ProtectionNeedType
    amount: Decimal
    is_secured: bool = False
    status: RecordStatus = RecordStatus.ACTIVE
    created_at: datetime | None = None
    updated_at: datetime | None = None
    deleted_at: datetime | None = None

    def __post_init__(self) -> None:
        if self.amount < Decimal(0):
            raise ValidationDomainError("Protection need amount must be non-negative.")
        if (self.status == RecordStatus.DELETED) != (self.deleted_at is not None):
            raise ValidationDomainError(
                "status='deleted' requires deleted_at timestamp (and vice versa)."
            )

    def soft_delete(self, *, now: datetime) -> None:
        self.status = RecordStatus.DELETED
        self.deleted_at = now


@dataclass(slots=True)
class ClientFinancialSummary:
    id: UUID
    organization_id: UUID
    subscription_id: UUID
    client_id: UUID
    annual_income: Decimal | None = None
    risk_tolerance: RiskTolerance | None = None
    target_retirement_age: int | None = None
    status: RecordStatus = RecordStatus.ACTIVE
    created_at: datetime | None = None
    updated_at: datetime | None = None
    deleted_at: datetime | None = None

    def __post_init__(self) -> None:
        if self.annual_income is not None and self.annual_income < Decimal(0):
            raise ValidationDomainError("annual_income must be non-negative.")
        if self.target_retirement_age is not None and not (
            0 <= self.target_retirement_age <= 130
        ):
            raise ValidationDomainError(
                "target_retirement_age must be between 0 and 130."
            )
        if (self.status == RecordStatus.DELETED) != (self.deleted_at is not None):
            raise ValidationDomainError(
                "status='deleted' requires deleted_at timestamp (and vice versa)."
            )


@dataclass(slots=True)
class ClientFinancialSnapshot:
    id: UUID
    organization_id: UUID
    subscription_id: UUID
    client_id: UUID
    version_number: int
    as_of_date: date
    label: str | None = None
    annual_income: Decimal | None = None
    risk_tolerance: RiskTolerance | None = None
    target_retirement_age: int | None = None
    created_by_membership_id: UUID | None = None
    created_by_agent_id: UUID | None = None
    status: FinancialSnapshotStatus = FinancialSnapshotStatus.DRAFT
    finalized_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    deleted_at: datetime | None = None

    def __post_init__(self) -> None:
        if self.version_number < 1:
            raise ValidationDomainError("version_number must be >= 1.")
        if self.label is not None:
            self.label = self.label.strip() or None
        if self.annual_income is not None and self.annual_income < Decimal(0):
            raise ValidationDomainError("annual_income must be non-negative.")
        if self.target_retirement_age is not None and not (
            0 <= self.target_retirement_age <= 130
        ):
            raise ValidationDomainError(
                "target_retirement_age must be between 0 and 130."
            )
        if (self.created_by_membership_id is None) == (
            self.created_by_agent_id is None
        ):
            raise ValidationDomainError(
                "Snapshot must have exactly one creator (membership or agent)."
            )
        if (
            self.status == FinancialSnapshotStatus.FINALIZED
            and self.finalized_at is None
        ):
            raise ValidationDomainError("Finalized snapshot requires finalized_at.")
        if (
            self.status == FinancialSnapshotStatus.DRAFT
            and self.finalized_at is not None
        ):
            raise ValidationDomainError("Draft snapshot cannot have finalized_at.")
        if (self.status == FinancialSnapshotStatus.DELETED) != (
            self.deleted_at is not None
        ):
            raise ValidationDomainError(
                "status='deleted' requires deleted_at timestamp (and vice versa)."
            )

    def ensure_editable(self) -> None:
        if self.status == FinancialSnapshotStatus.FINALIZED:
            raise SnapshotFinalizedError(
                "Finalized financial snapshots cannot be modified."
            )
        if self.status != FinancialSnapshotStatus.DRAFT:
            raise InvalidStateTransitionError(
                f"Financial snapshot cannot be edited from status '{self.status}'."
            )

    def finalize(self, *, now: datetime) -> None:
        self.ensure_editable()
        self.status = FinancialSnapshotStatus.FINALIZED
        self.finalized_at = now

    def soft_delete(self, *, now: datetime) -> None:
        self.status = FinancialSnapshotStatus.DELETED
        self.deleted_at = now


@dataclass(slots=True)
class ClientExpense:
    id: UUID
    organization_id: UUID
    subscription_id: UUID
    client_id: UUID
    snapshot_id: UUID
    description: str
    amount: Decimal
    frequency: CashFlowFrequency
    status: RecordStatus = RecordStatus.ACTIVE
    created_at: datetime | None = None
    updated_at: datetime | None = None
    deleted_at: datetime | None = None

    def __post_init__(self) -> None:
        self.description = _validate_item_description(self.description, "Expense")
        if self.amount <= Decimal(0):
            raise ValidationDomainError("Expense amount must be strictly positive.")


@dataclass(slots=True)
class ClientIncome:
    id: UUID
    organization_id: UUID
    subscription_id: UUID
    client_id: UUID
    snapshot_id: UUID
    description: str
    amount: Decimal
    frequency: CashFlowFrequency
    status: RecordStatus = RecordStatus.ACTIVE
    created_at: datetime | None = None
    updated_at: datetime | None = None
    deleted_at: datetime | None = None

    def __post_init__(self) -> None:
        self.description = _validate_item_description(self.description, "Income")
        if self.amount <= Decimal(0):
            raise ValidationDomainError("Income amount must be strictly positive.")


@dataclass(slots=True)
class ClientAsset:
    id: UUID
    organization_id: UUID
    subscription_id: UUID
    client_id: UUID
    snapshot_id: UUID
    description: str
    value: Decimal
    status: RecordStatus = RecordStatus.ACTIVE
    created_at: datetime | None = None
    updated_at: datetime | None = None
    deleted_at: datetime | None = None

    def __post_init__(self) -> None:
        self.description = _validate_item_description(self.description, "Asset")
        if self.value <= Decimal(0):
            raise ValidationDomainError("Asset value must be strictly positive.")


@dataclass(slots=True)
class ClientDebt:
    id: UUID
    organization_id: UUID
    subscription_id: UUID
    client_id: UUID
    snapshot_id: UUID
    description: str
    balance: Decimal
    interest_rate: Decimal
    status: RecordStatus = RecordStatus.ACTIVE
    created_at: datetime | None = None
    updated_at: datetime | None = None
    deleted_at: datetime | None = None

    def __post_init__(self) -> None:
        self.description = _validate_item_description(self.description, "Debt")
        if self.balance <= Decimal(0):
            raise ValidationDomainError("Debt balance must be strictly positive.")
        if self.interest_rate < Decimal(0):
            raise ValidationDomainError("Debt interest_rate must be non-negative.")


@dataclass(frozen=True, slots=True)
class GoalTypeOption:
    code: str
    name: str
    duration: GoalDuration
    category: str


@dataclass(slots=True)
class ClientGoal:
    id: UUID
    organization_id: UUID
    subscription_id: UUID
    client_id: UUID
    name: str
    duration: GoalDuration | None = None
    goal_type: str | None = None
    category: str | None = None
    status: GoalStatus = GoalStatus.ACTIVE
    created_at: datetime | None = None
    updated_at: datetime | None = None
    deleted_at: datetime | None = None

    def __post_init__(self) -> None:
        self.name = self.name.strip()
        if not self.name:
            raise ValidationDomainError("Goal name cannot be empty.")
        if self.goal_type is not None:
            clean_type = self.goal_type.strip().lower()
            self.goal_type = clean_type or None
        if self.category is not None:
            clean_cat = self.category.strip()
            self.category = clean_cat or None
        if (self.status == GoalStatus.DELETED) != (self.deleted_at is not None):
            raise ValidationDomainError(
                "Deleted goals must set both status='deleted' and deleted_at."
            )

    def soft_delete(self, *, now: datetime) -> None:
        self.status = GoalStatus.DELETED
        self.deleted_at = now
