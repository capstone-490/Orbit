# 50% or more Ai-generated code

"""
this file defines the repository interfaces used by the app
repositories handle reading and saving data from the database
keep database operations separate from business logic
actual database queries are implemented in other classes
"""

from abc import ABC, abstractmethod
from datetime import date, datetime
from uuid import UUID

from app.domain.entities import (
    AdvisorProfile,
    AdvisorSessionRecord,
    AuthzTupleSpec,
    AvailabilityOverride,
    AvailabilityRule,
    Booking,
    Client,
    ClientAsset,
    ClientDebt,
    ClientExpense,
    ClientFinancialSnapshot,
    ClientFinancialSummary,
    ClientGoal,
    ClientIncome,
    ClientPresentation,
    ClientProtectionNeed,
    ExternalCalendarConnection,
    GoalTypeOption,
    Meeting,
    MeetingType,
    Note,
    NoteHistoryEntry,
    PublicBookingLink,
    Task,
)
from app.domain.enums import (
    CalendarConnectionStatus,
    CalendarProvider,
    MeetingCompletionStatus,
    TaskCategory,
    TaskPriority,
    TaskStatus,
    TaskType,
)
from app.domain.structs import (
    AdvisorBookingLinkSummary,
    BookingNotificationContext,
    FeatureFlagOverride,
    FeatureFlagRecord,
    FlagTargetType,
    MeetingListItem,
    PriorityActionCandidate,
    TaskListItem,
    TimeWindow,
)


class AbstractIdentityRepository(ABC):
    """Handles global identities, temporary local credentials, and tenant bootstrap."""

    @abstractmethod
    async def provision_local_advisor(
        self,
        *,
        identity_id: UUID,
        organization_id: UUID,
        subscription_id: UUID,
        membership_id: UUID,
        advisor_profile_id: UUID,
        email: str,
        display_name: str,
        organization_name: str,
        timezone: str,
        password_hash: str,
    ) -> AdvisorSessionRecord:
        """
        Atomically creates identity, local_credentials, active organization,
        default subscription, membership, and advisor_profile.
        Raises DuplicateEmailError on uq_identities_local_email collision.
        """
        raise NotImplementedError

    @abstractmethod
    async def get_local_advisor_by_email(
        self, email: str
    ) -> AdvisorSessionRecord | None:
        """Looks up active local identity + primary active org/subscription/advisor profile."""
        raise NotImplementedError

    @abstractmethod
    async def get_advisor_session_by_membership(
        self,
        *,
        organization_id: UUID,
        membership_id: UUID,
        subscription_id: UUID,
    ) -> AdvisorSessionRecord | None:
        raise NotImplementedError

    @abstractmethod
    async def replace_password_reset_token(
        self,
        *,
        identity_id: UUID,
        token_hash: str,
        expires_at: datetime,
    ) -> None:
        """Invalidates any prior unused tokens for identity_id and inserts a fresh one."""
        raise NotImplementedError

    @abstractmethod
    async def is_reset_token_valid(self, *, token_hash: str, now: datetime) -> bool:
        raise NotImplementedError

    @abstractmethod
    async def consume_reset_token_and_update_password(
        self,
        *,
        token_hash: str,
        new_password_hash: str,
        now: datetime,
    ) -> UUID | None:
        """Atomically consumes valid reset token and updates local_credentials. Returns identity_id."""
        raise NotImplementedError


class AbstractAdvisorRepository(ABC):
    """Tenant-scoped CRUD for advisor_profiles."""

    @abstractmethod
    async def get_by_membership_id(
        self,
        organization_id: UUID,
        membership_id: UUID,
        *,
        for_update: bool = False,
    ) -> AdvisorProfile | None:
        raise NotImplementedError

    @abstractmethod
    async def list_active_booking_links(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        advisor_membership_id: UUID,
        now: datetime,
    ) -> list[AdvisorBookingLinkSummary]:
        raise NotImplementedError

    @abstractmethod
    async def save(self, profile: AdvisorProfile) -> None:
        raise NotImplementedError


class AbstractScheduleRepository(ABC):
    """Read-only repository for resolving booking links and advisor schedules."""

    @abstractmethod
    async def get_active_booking_link(
        self,
        public_token: str,
        now: datetime,
    ) -> tuple[PublicBookingLink, MeetingType, str] | None:
        """Returns PublicBookingLink, MeetingType, advisor_display_name based on token provided."""
        raise NotImplementedError

    @abstractmethod
    async def get_advisor_rules(
        self,
        organization_id: UUID,
        advisor_membership_id: UUID,
    ) -> list[AvailabilityRule]:
        raise NotImplementedError

    @abstractmethod
    async def get_advisor_overrides(
        self,
        organization_id: UUID,
        advisor_membership_id: UUID,
        start_date: date,
        end_date: date,
    ) -> list[AvailabilityOverride]:
        raise NotImplementedError

    @abstractmethod
    async def get_opaque_busy_windows(
        self,
        organization_id: UUID,
        advisor_membership_id: UUID,
        search_window: TimeWindow,
        now: datetime,
        exclude_booking_id: UUID | None = None,
    ) -> list[TimeWindow]:
        """Fetch anonymous busy intervals from active bookings and meetings."""
        raise NotImplementedError

    @abstractmethod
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
        raise NotImplementedError

    @abstractmethod
    async def replace_default_rules(
        self,
        organization_id: UUID,
        advisor_membership_id: UUID,
        rules: list[AvailabilityRule],
    ) -> None:
        """Atomically replaces all default (valid_until IS NULL) rules for an advisor."""
        raise NotImplementedError

    @abstractmethod
    async def delete_period_schedule(
        self,
        organization_id: UUID,
        advisor_membership_id: UUID,
        *,
        valid_from: date,
        valid_until: date,
        vacation_reason: str,
    ) -> None:
        """Deletes period-scoped rules and any vacation overrides tagged with vacation_reason."""
        raise NotImplementedError

    @abstractmethod
    async def add_rules(self, rules: list[AvailabilityRule]) -> None:
        raise NotImplementedError

    @abstractmethod
    async def delete_day_overrides(
        self,
        organization_id: UUID,
        advisor_membership_id: UUID,
        override_date: date,
        *,
        reason: str | None = None,
    ) -> None:
        """Deletes overrides for a date, or only those matching `reason` when given."""
        raise NotImplementedError

    @abstractmethod
    async def add_overrides(self, overrides: list[AvailabilityOverride]) -> None:
        raise NotImplementedError


class AbstractBookingRepository(ABC):
    @abstractmethod
    async def get_by_id(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        booking_id: UUID,
        *,
        for_update: bool = False,
    ) -> Booking | None:
        raise NotImplementedError

    @abstractmethod
    async def get_by_idempotency_key(
        self,
        organization_id: UUID,
        idempotency_key: str,
    ) -> Booking | None:
        """Prevents duplicate holds/bookings if user re-submits or their network retries."""
        raise NotImplementedError

    @abstractmethod
    async def get_by_cancel_token_hash(
        self,
        cancel_token_hash: str,
        *,
        for_update: bool = False,
    ) -> Booking | None:
        """Looks up a CONFIRMED booking using the hash of the cancellation token."""
        raise NotImplementedError

    @abstractmethod
    async def get_notification_context(
        self,
        *,
        organization_id: UUID,
        subscription_id: UUID,
        booking_id: UUID,
    ) -> BookingNotificationContext | None:
        """Resolves advisor, prospect/client, and meeting link details for emails."""
        raise NotImplementedError

    @abstractmethod
    async def add(self, booking: Booking) -> None:
        """
        Inserts a new Booking (HELD or CONFIRMED).
        Must raise SlotOverlapConflictError if PostgreSQL rejects the insert with SQLSTATE 23P01.
        """
        raise NotImplementedError

    @abstractmethod
    async def save(self, booking: Booking) -> None:
        """Persist state."""
        raise NotImplementedError

    @abstractmethod
    async def upsert_prospect_and_provision_client(
        self,
        *,
        organization_id: UUID,
        subscription_id: UUID,
        advisor_membership_id: UUID,
        email: str,
        full_name: str,
        phone: str | None,
        company_name: str | None,
    ) -> tuple[UUID, UUID | None]:
        """Upserts the prospect in public_prospects and creates client entry as provisioning."""
        raise NotImplementedError

    @abstractmethod
    async def create_internal_meeting(
        self,
        *,
        booking: Booking,
        meeting_type: MeetingType,
        prospect_full_name: str,
        prospect_email: str,
        now: datetime | None = None,
    ) -> UUID:
        """Creates the advisor's private meetings row linked to the booking."""
        raise NotImplementedError

    @abstractmethod
    async def sync_from_internal_meeting_reschedule(
        self,
        *,
        organization_id: UUID,
        subscription_id: UUID,
        internal_meeting_id: UUID,
        new_slot: TimeWindow,
    ) -> None:
        """Updates any linked HELD/CONFIRMED booking when an advisor reschedules a meeting."""
        raise NotImplementedError

    @abstractmethod
    async def update_internal_meeting_schedule(
        self,
        *,
        organization_id: UUID,
        subscription_id: UUID,
        internal_meeting_id: UUID,
        new_slot: TimeWindow,
    ) -> None:
        """Updates meetings.scheduled_range and sets completion_status = rescheduled."""
        raise NotImplementedError

    @abstractmethod
    async def cancel_internal_meeting(
        self,
        *,
        organization_id: UUID,
        subscription_id: UUID,
        internal_meeting_id: UUID,
    ) -> None:
        """Sets meetings.status = cancelled, is_busy = false, and cancels pending agent tasks."""
        raise NotImplementedError

    @abstractmethod
    async def cancel_by_internal_meeting(
        self,
        *,
        organization_id: UUID,
        subscription_id: UUID,
        internal_meeting_id: UUID,
        now: datetime,
        reason: str = "Cancelled by advisor",
    ) -> None:
        """Cancels any linked HELD/CONFIRMED booking when an advisor cancels/deletes a meeting."""
        raise NotImplementedError


class AbstractClientRepository(ABC):
    """Repository contract for clients table CRUD operations."""

    @abstractmethod
    async def get_by_id(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        client_id: UUID,
        *,
        advisor_membership_id: UUID | None = None,
        for_update: bool = False,
    ) -> Client | None:
        raise NotImplementedError

    @abstractmethod
    async def list_by_subscription(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        *,
        advisor_membership_id: UUID | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Client]:
        """Lists active/provisioning clients in a subscription."""
        raise NotImplementedError

    @abstractmethod
    async def add(self, client: Client) -> None:
        """
        Inserts a new Client.
        Raises DuplicateClientEmailError if uq_clients_subscription_email is violated (SQLSTATE 23505).
        """
        raise NotImplementedError

    @abstractmethod
    async def save(self, client: Client) -> None:
        """
        Updates an existing Client (including profile edits, onboarding_stage, or soft_delete).
        Raises DuplicateClientEmailError on email collision.
        """
        raise NotImplementedError


class AbstractFeatureFlagRepository(ABC):
    @abstractmethod
    async def get_all(self) -> dict[str, bool]:
        raise NotImplementedError

    @abstractmethod
    async def get_all_records(self) -> list[FeatureFlagRecord]:
        raise NotImplementedError

    @abstractmethod
    async def get_by_name(self, name: str) -> FeatureFlagRecord | None:
        raise NotImplementedError

    @abstractmethod
    async def get_overrides_for_subject(
        self,
        *,
        organization_id: UUID | None = None,
        identity_id: UUID | None = None,
        flag_name: str | None = None,
    ) -> list[FeatureFlagOverride]:
        raise NotImplementedError

    @abstractmethod
    async def seed_missing(self, flags: list[dict]) -> int:
        raise NotImplementedError

    @abstractmethod
    async def set_enabled(
        self,
        name: str,
        enabled: bool,
        *,
        rollout_percent: int | None = None,
        salt: str | None = None,
        description: str | None = None,
        updated_by: str | None = None,
    ) -> None:
        raise NotImplementedError

    @abstractmethod
    async def set_override(
        self,
        flag_name: str,
        *,
        target_type: FlagTargetType,
        target_id: UUID,
        enabled: bool,
        reason: str | None = None,
        updated_by: str | None = None,
    ) -> None:
        raise NotImplementedError

    @abstractmethod
    async def delete_override(
        self,
        flag_name: str,
        *,
        target_type: FlagTargetType,
        target_id: UUID,
    ) -> bool:
        raise NotImplementedError


class AbstractNoteRepository(ABC):
    @abstractmethod
    async def get_by_id(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        note_id: UUID,
        *,
        advisor_membership_id: UUID | None = None,
        for_update: bool = False,
    ) -> tuple[Note, UUID | None] | None:
        """Returns (Note, client.primary_advisor_membership_id) if active & visible."""
        raise NotImplementedError

    @abstractmethod
    async def list_by_client(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        client_id: UUID,
        *,
        advisor_membership_id: UUID | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Note]:
        raise NotImplementedError

    @abstractmethod
    async def list_history(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        note_id: UUID,
    ) -> list[NoteHistoryEntry]:
        """Returns archived versions of a note ordered newest-version first."""
        raise NotImplementedError

    @abstractmethod
    async def add(self, note: Note) -> None:
        raise NotImplementedError

    @abstractmethod
    async def save(self, note: Note) -> None:
        raise NotImplementedError

    @abstractmethod
    async def archive_version(
        self,
        *,
        organization_id: UUID,
        subscription_id: UUID,
        note_id: UUID,
        version_number: int,
        title: str,
        content: str,
        edited_by_membership_id: UUID | None,
        edited_by_agent_id: UUID | None,
        version_updated_at: datetime,
    ) -> None:
        """Appends an immutable version snapshot to note_history."""
        raise NotImplementedError


class AbstractClientPresentationRepository(ABC):
    @abstractmethod
    async def list_for_client(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        client_id: UUID,
    ) -> list[ClientPresentation]:
        raise NotImplementedError

    @abstractmethod
    async def set_status(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        client_id: UUID,
        presentation_slug: str,
        status: str,
    ) -> ClientPresentation | None:
        raise NotImplementedError


class AbstractMeetingRepository(ABC):
    @abstractmethod
    async def get_by_id(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        meeting_id: UUID,
        *,
        advisor_membership_id: UUID | None = None,
        for_update: bool = False,
    ) -> Meeting | None:
        raise NotImplementedError

    @abstractmethod
    async def list_for_advisor(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        advisor_membership_id: UUID,
        *,
        client_id: UUID | None = None,
        completion_status: MeetingCompletionStatus | None = None,
        start_after: datetime | None = None,
        end_before: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
        newest_first: bool = False,
    ) -> list[MeetingListItem]:
        raise NotImplementedError

    @abstractmethod
    async def add(self, meeting: Meeting) -> None:
        """Raises SlotOverlapConflictError on PostgreSQL SQLSTATE 23P01."""
        raise NotImplementedError

    @abstractmethod
    async def save(self, meeting: Meeting) -> None:
        """Raises SlotOverlapConflictError on PostgreSQL SQLSTATE 23P01."""
        raise NotImplementedError


class AbstractTaskRepository(ABC):
    @abstractmethod
    async def get_by_id(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        task_id: UUID,
        *,
        advisor_membership_id: UUID | None = None,
        for_update: bool = False,
    ) -> Task | None:
        raise NotImplementedError

    @abstractmethod
    async def list_for_advisor(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        advisor_membership_id: UUID,
        *,
        client_id: UUID | None = None,
        task_type: TaskType | None = None,
        category: TaskCategory | None = None,
        task_status: TaskStatus | None = None,
        priority: TaskPriority | None = None,
        limit: int = 50,
        offset: int = 0,
        newest_first: bool = False,
    ) -> list[TaskListItem]:
        raise NotImplementedError

    @abstractmethod
    async def list_for_meeting(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        advisor_membership_id: UUID,
        meeting_id: UUID,
    ) -> list[Task]:
        raise NotImplementedError

    @abstractmethod
    async def clear_meeting_link(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        advisor_membership_id: UUID,
        meeting_id: UUID,
    ) -> None:
        raise NotImplementedError

    @abstractmethod
    async def list_priority_action_candidates(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        advisor_membership_id: UUID,
        *,
        due_before_or_at: datetime,
        active_statuses: tuple[TaskStatus, ...],
        task_type: TaskType | None = TaskType.FOLLOW_UP,
    ) -> list[PriorityActionCandidate]:
        raise NotImplementedError

    @abstractmethod
    async def add(self, task: Task) -> None:
        raise NotImplementedError

    @abstractmethod
    async def save(self, task: Task, *, expected_version: int) -> None:
        """Enforces optimistic locking; raises ConcurrencyConflictError if version drifted."""
        raise NotImplementedError


class AbstractCalendarConnectionRepository(ABC):
    @abstractmethod
    async def get_by_advisor(
        self,
        organization_id: UUID,
        advisor_membership_id: UUID,
        provider: CalendarProvider = CalendarProvider.GOOGLE,
    ) -> ExternalCalendarConnection | None:
        raise NotImplementedError

    @abstractmethod
    async def upsert(self, connection: ExternalCalendarConnection) -> None:
        raise NotImplementedError

    @abstractmethod
    async def update_calendar_id(
        self,
        organization_id: UUID,
        advisor_membership_id: UUID,
        provider: CalendarProvider,
        external_calendar_id: str,
    ) -> None:
        raise NotImplementedError

    @abstractmethod
    async def update_status(
        self,
        organization_id: UUID,
        advisor_membership_id: UUID,
        provider: CalendarProvider,
        status: CalendarConnectionStatus,
    ) -> None:
        raise NotImplementedError

    @abstractmethod
    async def delete_by_advisor(
        self,
        organization_id: UUID,
        advisor_membership_id: UUID,
        provider: CalendarProvider = CalendarProvider.GOOGLE,
    ) -> None:
        raise NotImplementedError


class AbstractOutboxRepository(ABC):
    """Writes OpenFGA outbox events and tuple projections in the active UoW transaction."""

    @abstractmethod
    async def enqueue_tuple_upserts(
        self,
        *,
        organization_id: UUID,
        aggregate_type: str,
        aggregate_id: UUID,
        tuples: list[AuthzTupleSpec],
        aggregate_version: int = 1,
    ) -> None:
        raise NotImplementedError

    @abstractmethod
    async def enqueue_tuple_revocations(
        self,
        *,
        organization_id: UUID,
        aggregate_type: str,
        aggregate_id: UUID,
        tuples: list[AuthzTupleSpec],
        aggregate_version: int = 1,
    ) -> None:
        raise NotImplementedError


class AbstractProtectionNeedRepository(ABC):
    @abstractmethod
    async def list_by_client(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        client_id: UUID,
    ) -> list[ClientProtectionNeed]:
        raise NotImplementedError

    @abstractmethod
    async def get_by_id(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        client_id: UUID,
        need_id: UUID,
        *,
        for_update: bool = False,
    ) -> ClientProtectionNeed | None:
        raise NotImplementedError

    @abstractmethod
    async def add_many(self, needs: list[ClientProtectionNeed]) -> None:
        raise NotImplementedError

    @abstractmethod
    async def save(self, need: ClientProtectionNeed) -> None:
        raise NotImplementedError


class AbstractFinancialRepository(ABC):
    @abstractmethod
    async def get_active_summary(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        client_id: UUID,
        *,
        for_update: bool = False,
    ) -> ClientFinancialSummary | None:
        raise NotImplementedError

    @abstractmethod
    async def upsert_summary(self, summary: ClientFinancialSummary) -> None:
        raise NotImplementedError

    @abstractmethod
    async def list_snapshots_by_client(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        client_id: UUID,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[ClientFinancialSnapshot]:
        raise NotImplementedError

    @abstractmethod
    async def get_snapshot_by_id(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        client_id: UUID,
        snapshot_id: UUID,
        *,
        for_update: bool = False,
    ) -> ClientFinancialSnapshot | None:
        raise NotImplementedError

    @abstractmethod
    async def get_latest_snapshot(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        client_id: UUID,
    ) -> ClientFinancialSnapshot | None:
        raise NotImplementedError

    @abstractmethod
    async def get_active_draft(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        client_id: UUID,
        *,
        for_update: bool = False,
    ) -> ClientFinancialSnapshot | None:
        raise NotImplementedError

    @abstractmethod
    async def get_next_version_number(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        client_id: UUID,
    ) -> int:
        raise NotImplementedError

    @abstractmethod
    async def add_snapshot(self, snapshot: ClientFinancialSnapshot) -> None:
        raise NotImplementedError

    @abstractmethod
    async def save_snapshot(self, snapshot: ClientFinancialSnapshot) -> None:
        raise NotImplementedError

    @abstractmethod
    async def get_snapshot_items(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        client_id: UUID,
        snapshot_id: UUID,
    ) -> tuple[
        list[ClientExpense],
        list[ClientIncome],
        list[ClientAsset],
        list[ClientDebt],
    ]:
        raise NotImplementedError

    @abstractmethod
    async def replace_draft_items(
        self,
        *,
        organization_id: UUID,
        subscription_id: UUID,
        client_id: UUID,
        snapshot_id: UUID,
        expenses: list[ClientExpense],
        incomes: list[ClientIncome],
        assets: list[ClientAsset],
        debts: list[ClientDebt],
        now: datetime,
    ) -> None:
        raise NotImplementedError

    @abstractmethod
    async def soft_delete_snapshot_items(
        self,
        *,
        organization_id: UUID,
        subscription_id: UUID,
        client_id: UUID,
        snapshot_id: UUID,
        now: datetime,
    ) -> None:
        raise NotImplementedError


class AbstractGoalRepository(ABC):
    @abstractmethod
    async def list_goal_types(self) -> list[GoalTypeOption]:
        raise NotImplementedError

    @abstractmethod
    async def list_by_client(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        client_id: UUID,
    ) -> list[ClientGoal]:
        raise NotImplementedError

    @abstractmethod
    async def get_by_id(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        client_id: UUID,
        goal_id: UUID,
        *,
        for_update: bool = False,
    ) -> ClientGoal | None:
        raise NotImplementedError

    @abstractmethod
    async def add_many(self, goals: list[ClientGoal]) -> None:
        raise NotImplementedError

    @abstractmethod
    async def save(self, goal: ClientGoal) -> None:
        raise NotImplementedError
