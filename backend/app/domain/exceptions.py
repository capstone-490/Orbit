# No substantial AI-generated code


class DomainError(Exception):
    """Base exception for all domain errors."""


class AuthenticationError(DomainError):
    """401 Unauthorized: missing, expired, or invalid authentication."""


class InvalidCredentialsError(AuthenticationError):
    """401 Unauthorized: wrong email or password."""


class AuthorizationDenied(DomainError):
    """403 Forbidden: authenticated caller lacks required permission."""


class ResourceNotFoundError(DomainError):
    """404 Not Found: missing resource or concealed foreign-tenant/cross-advisor resource."""


class AuthorizationServiceUnavailable(DomainError):
    """503 Service Unavailable: OpenFGA or policy engine unreachable (fail-closed)."""


class ConflictError(DomainError):
    """409 Conflict: unique constraint, state conflict, or optimistic lock collision."""


class ConcurrencyConflictError(ConflictError):
    """409 Conflict: optimistic lock version mismatch."""


class DuplicateEmailError(ConflictError):
    """409 Conflict: an active identity already uses this email."""


class DuplicateClientEmailError(ConflictError):
    """409 Conflict: an active client in the same subscription already uses this email."""


class InvalidResetTokenError(DomainError):
    """400 Bad Request: password reset token is invalid, expired, or already used."""


class ValidationDomainError(DomainError):
    """422 Unprocessable Content: domain invariant violation."""


class AdvisorProfileNotFoundError(ResourceNotFoundError):
    """404 Not Found: advisor profile does not exist in this organization."""


class ClientNotFoundError(ResourceNotFoundError):
    """404 Not Found: client does not exist or is not accessible to this advisor."""


class BookingDomainError(DomainError):
    """Base exception for public booking errors."""


class InvalidTimeWindowError(BookingDomainError, ValidationDomainError):
    """422 Unprocessable Content: end_time <= start_time or duration > 24h."""


class BookingLinkInvalidError(BookingDomainError, ResourceNotFoundError):
    """404 Not Found: public_token unknown/inactive/expired."""


class InvalidSlotSelectionError(BookingDomainError, ValidationDomainError):
    """422 Unprocessable Content: slot violates notice, advance window, or hours."""


class SlotOverlapConflictError(BookingDomainError, ConflictError):
    """409 Conflict: PostgreSQL SQLSTATE 23P01 schedule overlap."""


class HoldExpiredError(BookingDomainError):
    """410 Gone: prospect tries to confirm after hold expires."""


class InvalidCancellationTokenError(BookingDomainError, ResourceNotFoundError):
    """404 Not Found: public cancellation token unknown or booking already cancelled."""


class NoteNotFoundError(ResourceNotFoundError):
    """404 Not Found: note does not exist or is not accessible to this advisor."""


class MeetingNotFoundError(ResourceNotFoundError):
    """404 Not Found: meeting does not exist or is not accessible to this advisor."""


class TaskNotFoundError(ResourceNotFoundError):
    """404 Not Found: task does not exist or is not accessible to this advisor."""


class InvalidStateTransitionError(ConflictError):
    """409 Conflict: entity state does not permit this operation."""


class IntegrationNotConnectedError(ConflictError):
    """409 Conflict: advisor has not connected or must reconnect external calendar."""


class ExternalIntegrationError(DomainError):
    """502 Bad Gateway: upstream third-party API call (e.g., Google Calendar/Meet) failed."""


class IntegrationNotConfiguredError(DomainError):
    """503 Service Unavailable: integration secrets or config missing on server."""


class ProtectionNeedNotFoundError(ResourceNotFoundError):
    """404 Not Found: protection need does not exist or is not accessible."""


class FinancialSnapshotNotFoundError(ResourceNotFoundError):
    """404 Not Found: financial snapshot does not exist or is not accessible."""


class SnapshotFinalizedError(InvalidStateTransitionError):
    """409 Conflict: finalized financial snapshots are immutable."""


class DraftSnapshotAlreadyExistsError(ConflictError):
    """409 Conflict: client already has an active draft financial snapshot."""


class GoalNotFoundError(ResourceNotFoundError):
    """Raised when a client financial goal does not exist or is inaccessible."""
