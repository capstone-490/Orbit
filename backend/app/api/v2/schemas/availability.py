from __future__ import annotations

from datetime import date, time
from itertools import pairwise
from typing import Literal

from pydantic import Field, field_validator, model_validator

from app.api.v2.schemas.base import (
    RequestSchema,
    ResponseSchema,
    validate_iana_timezone,
)
from app.services.availability import DEFAULT_TIMEZONE, WEEKDAYS, GroupType, Weekday


def _check_no_overlap(ranges: list[TimeRangeInput]) -> None:
    ordered = sorted(ranges, key=lambda r: r.start_time)
    for earlier, later in pairwise(ordered):
        if later.start_time < earlier.end_time:
            raise ValueError("Time ranges on the same day must not overlap.")


class TimeRangeInput(RequestSchema):
    start_time: time
    end_time: time

    @model_validator(mode="after")
    def check_order(self) -> TimeRangeInput:
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time.")
        return self


class SchemeBlockRequest(TimeRangeInput):
    days: list[Weekday] = Field(min_length=1)

    @field_validator("days")
    @classmethod
    def deduplicate_days(cls, value: list[Weekday]) -> list[Weekday]:
        return list(dict.fromkeys(value))


class SchemeRequest(RequestSchema):
    """Weekly hours, e.g. weekdays 9-12 and 13-17."""

    timezone: str = DEFAULT_TIMEZONE
    blocks: list[SchemeBlockRequest] = Field(min_length=1)

    _check_timezone = field_validator("timezone")(validate_iana_timezone)

    @model_validator(mode="after")
    def check_no_overlap(self) -> SchemeRequest:
        for day in WEEKDAYS:
            _check_no_overlap([b for b in self.blocks if day in b.days])
        return self


class DayScheduleRequest(RequestSchema):
    """Hours for one date. Empty windows means the day off."""

    timezone: str = DEFAULT_TIMEZONE
    windows: list[TimeRangeInput] = Field(default_factory=list)

    _check_timezone = field_validator("timezone")(validate_iana_timezone)

    @model_validator(mode="after")
    def check_no_overlap(self) -> DayScheduleRequest:
        _check_no_overlap(self.windows)
        return self


class BreaksRequest(DayScheduleRequest):
    """One-off breaks taken out of a day's hours."""

    windows: list[TimeRangeInput] = Field(min_length=1)


class PresetRequest(RequestSchema):
    """A pre-made scheme. Vacation means no availability."""

    preset: Literal["vacation"]


class SchemeBlockResponse(ResponseSchema):
    days: list[Weekday]
    start_time: time
    end_time: time


class SchemeResponse(ResponseSchema):
    timezone: str
    blocks: list[SchemeBlockResponse]


class AvailabilityGroupResponse(ResponseSchema):
    type: GroupType
    availability: list[list[float]]
    dates: list[date]
