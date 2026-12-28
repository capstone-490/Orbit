from enum import StrEnum


class IdentityStatus(StrEnum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    DELETED = "deleted"


class OrganizationStatus(StrEnum):
    PROVISIONING = "provisioning"
    ACTIVE = "active"
    SUSPENDED = "suspended"
    DELETED = "deleted"


class MembershipStatus(StrEnum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    REVOKED = "revoked"


class SubscriptionStatus(StrEnum):
    PROVISIONING = "provisioning"
    ACTIVE = "active"
    SUSPENDED = "suspended"
    DELETED = "deleted"


class BookingStatus(StrEnum):
    HELD = "HELD"
    CONFIRMED = "CONFIRMED"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"


class CalendarProvider(StrEnum):
    GOOGLE = "google"
    MICROSOFT = "microsoft"


class CalendarConnectionStatus(StrEnum):
    ACTIVE = "active"
    NEEDS_RECONNECT = "needs_reconnect"
    REVOKED = "revoked"


class ClientStatus(StrEnum):
    PROVISIONING = "provisioning"
    ACTIVE = "active"
    INACTIVE = "inactive"
    ARCHIVED = "archived"
    DELETED = "deleted"


class MeetingMode(StrEnum):
    VIDEO = "video"
    PHONE = "phone"
    IN_PERSON = "in_person"


class MeetingCompletionStatus(StrEnum):
    SCHEDULED = "scheduled"
    RESCHEDULED = "rescheduled"
    COMPLETED = "completed"
    NO_SHOW = "no_show"
    CANCELLED = "cancelled"


class OnboardingStage(StrEnum):
    CORPORATE_INTRODUCTION = "corporate_introduction"
    INVESTMENT_EDUCATION = "investment_education"
    TAX_EDUCATION = "tax_education"
    INSURANCE_EDUCATION = "insurance_education"
    FINANCIAL_NEEDS_ANALYSIS = "financial_needs_analysis"
    FINANCIAL_PLAN = "financial_plan"


class RecordStatus(StrEnum):
    ACTIVE = "active"
    DELETED = "deleted"


class ProtectionNeedType(StrEnum):
    DEBT_REPAYMENT = "debt_repayment"
    INCOME_REPLACEMENT = "income_replacement"
    MORTGAGE_REPAYMENT = "mortgage_repayment"
    EDUCATION_FUNDING = "education_funding"
    FINAL_EXPENSES = "final_expenses"
    EMERGENCY_FUND = "emergency_fund"


class RiskTolerance(StrEnum):
    CONSERVATIVE = "conservative"
    MODERATE = "moderate"
    AGGRESSIVE = "aggressive"


class CashFlowFrequency(StrEnum):
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    ANNUALLY = "annually"


class FinancialSnapshotStatus(StrEnum):
    DRAFT = "draft"
    FINALIZED = "finalized"
    DELETED = "deleted"


class TaskType(StrEnum):
    GENERAL = "general"
    FOLLOW_UP = "follow_up"
    AGENT_PREP = "agent_prep"


class TaskPriority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class TaskStatus(StrEnum):
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    IN_REVIEW = "in_review"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    FAILED = "failed"


class TaskCategory(StrEnum):
    PRESENTATIONS = "presentations"
    FOLLOW_UPS = "follow_ups"


class GoalDuration(StrEnum):
    SHORT_TERM = "short_term"
    MEDIUM_TERM = "medium_term"
    LONG_TERM = "long_term"


class GoalStatus(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    ACHIEVED = "achieved"
    ARCHIVED = "archived"
    DELETED = "deleted"
