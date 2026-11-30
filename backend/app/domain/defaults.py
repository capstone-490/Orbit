# 50% or more AI-generated code
from __future__ import annotations

from datetime import time
from typing import TypedDict

from app.domain.enums import MeetingMode


class MeetingTypeDefault(TypedDict):
    slug: str
    title: str
    description: str
    duration_minutes: int
    slot_interval_minutes: int
    buffer_before_minutes: int
    buffer_after_minutes: int
    minimum_notice_minutes: int
    max_days_in_advance: int
    meeting_mode: str


# Schema day_of_week: 0 = Sunday .. 6 = Saturday
DEFAULT_WORKDAYS: tuple[int, ...] = (1, 2, 3, 4, 5)

# Recurring split shift gives a permanent, DST-safe 12:00-13:00 lunch break.
DEFAULT_WORKING_BLOCKS: tuple[tuple[time, time], ...] = (
    (time(8, 0), time(12, 0)),
    (time(13, 0), time(17, 0)),
)

DEFAULT_BOOKING_LINK_TTL_DAYS = 365

DEFAULT_MEETING_TYPES: tuple[MeetingTypeDefault, ...] = (
    {
        "slug": "corporate_introduction",
        "title": "Corporate Introduction",
        "description": "Introduction to the advisor, services, partner companies, and approach.",
        "duration_minutes": 30,
        "slot_interval_minutes": 30,
        "buffer_before_minutes": 5,
        "buffer_after_minutes": 10,
        "minimum_notice_minutes": 60,
        "max_days_in_advance": 60,
        "meeting_mode": MeetingMode.VIDEO.value,
    },
    {
        "slug": "investment_education",
        "title": "Investment Education",
        "description": "Overview of investment vehicles, asset allocation, and risk tolerance.",
        "duration_minutes": 30,
        "slot_interval_minutes": 30,
        "buffer_before_minutes": 5,
        "buffer_after_minutes": 10,
        "minimum_notice_minutes": 60,
        "max_days_in_advance": 60,
        "meeting_mode": MeetingMode.VIDEO.value,
    },
    {
        "slug": "tax_education",
        "title": "Tax Education",
        "description": "Strategies for tax-efficient saving, registered accounts, and deductions.",
        "duration_minutes": 30,
        "slot_interval_minutes": 30,
        "buffer_before_minutes": 5,
        "buffer_after_minutes": 10,
        "minimum_notice_minutes": 60,
        "max_days_in_advance": 60,
        "meeting_mode": MeetingMode.VIDEO.value,
    },
    {
        "slug": "insurance_education",
        "title": "Insurance Education",
        "description": "Review of life, disability, and critical illness protection options.",
        "duration_minutes": 30,
        "slot_interval_minutes": 30,
        "buffer_before_minutes": 5,
        "buffer_after_minutes": 10,
        "minimum_notice_minutes": 60,
        "max_days_in_advance": 60,
        "meeting_mode": MeetingMode.VIDEO.value,
    },
    {
        "slug": "financial_needs_analysis",
        "title": "Financial Needs Analysis",
        "description": "Deep-dive assessment of cash flow, net worth, liabilities, and goals.",
        "duration_minutes": 30,
        "slot_interval_minutes": 30,
        "buffer_before_minutes": 5,
        "buffer_after_minutes": 10,
        "minimum_notice_minutes": 60,
        "max_days_in_advance": 60,
        "meeting_mode": MeetingMode.VIDEO.value,
    },
    {
        "slug": "financial_plan",
        "title": "Financial Plan",
        "description": "Walkthrough and implementation of your personalized financial plan.",
        "duration_minutes": 30,
        "slot_interval_minutes": 30,
        "buffer_before_minutes": 5,
        "buffer_after_minutes": 10,
        "minimum_notice_minutes": 60,
        "max_days_in_advance": 60,
        "meeting_mode": MeetingMode.VIDEO.value,
    },
)
