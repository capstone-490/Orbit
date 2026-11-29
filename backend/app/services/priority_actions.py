# 50% or more AI-generated code
"""Ranking rules for the advisor dashboard's priority actions.

The criteria are documented in docs/priority-actions.md. Keep the two in sync.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from uuid import UUID
from zoneinfo import ZoneInfo

from app.domain.enums import OnboardingStage, TaskPriority, TaskStatus
from app.domain.structs import PriorityActionCandidate

ACTIVE_STATUSES: tuple[TaskStatus, ...] = (
    TaskStatus.TODO,
    TaskStatus.IN_PROGRESS,
    TaskStatus.IN_REVIEW,
)
# A follow-up is "due soon" when it is due within this many days (0 = today).
DUE_SOON_DAYS = 2
# High-priority follow-ups are surfaced up to this many days ahead.
HIGH_PRIORITY_WINDOW_DAYS = 7

URGENCY_ORDER = {"overdue": 0, "due_soon": 1, "high_priority": 2}
PRIORITY_ORDER = {
    TaskPriority.HIGH: 0,
    TaskPriority.MEDIUM: 1,
    TaskPriority.LOW: 2,
}


@dataclass(frozen=True, slots=True)
class RankedPriorityAction:
    task_id: UUID
    client_id: UUID
    client_name: str
    title: str
    onboarding_stage: OnboardingStage | None
    due_date: date
    priority: TaskPriority
    task_status: TaskStatus
    urgency: str
    days_until_due: int
    urgency_reason: str


def classify_urgency(
    status: TaskStatus,
    priority: TaskPriority,
    due_date: date,
    today: date,
) -> str | None:
    if status not in ACTIVE_STATUSES:
        return None
    days_until_due = (due_date - today).days
    if days_until_due < 0:
        return "overdue"
    if days_until_due <= DUE_SOON_DAYS:
        return "due_soon"
    if priority == TaskPriority.HIGH and days_until_due <= HIGH_PRIORITY_WINDOW_DAYS:
        return "high_priority"
    return None


def describe_urgency(urgency: str, days_until_due: int) -> str:
    if urgency == "overdue":
        days = -days_until_due
        return f"Overdue by {days} day{'s' if days != 1 else ''}"
    if days_until_due == 0:
        return "Due today"
    if days_until_due == 1:
        return "Due tomorrow"
    if urgency == "due_soon":
        return f"Due in {days_until_due} days"
    return f"High priority, due in {days_until_due} days"


def rank_priority_actions(
    candidates: list[PriorityActionCandidate],
    *,
    today: date,
    tz: ZoneInfo,
) -> list[RankedPriorityAction]:
    actions: list[RankedPriorityAction] = []
    for item in candidates:
        local_due = item.due_at.astimezone(tz).date()
        urgency = classify_urgency(item.task_status, item.priority, local_due, today)
        if urgency is None:
            continue
        days_until_due = (local_due - today).days
        actions.append(
            RankedPriorityAction(
                task_id=item.task_id,
                client_id=item.client_id,
                client_name=item.client_name,
                title=item.title,
                onboarding_stage=item.onboarding_stage,
                due_date=local_due,
                priority=item.priority,
                task_status=item.task_status,
                urgency=urgency,
                days_until_due=days_until_due,
                urgency_reason=describe_urgency(urgency, days_until_due),
            )
        )

    actions.sort(
        key=lambda a: (
            URGENCY_ORDER[a.urgency],
            PRIORITY_ORDER.get(a.priority, len(PRIORITY_ORDER)),
            a.due_date,
            str(a.task_id),
        )
    )
    return actions
