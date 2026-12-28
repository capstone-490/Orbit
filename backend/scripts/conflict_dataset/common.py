# Above 50% AI-generated
"""Shared types, constants and helpers for the conflict dataset builders."""

import random
from collections import defaultdict
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from scripts.synthetic.generator import GOAL_TEMPLATES, MEETING_STATUS_CUTOFF

Row = dict[str, Any]
Side = dict[str, Any]
CaseParts = tuple[Side, Side, str]

STORED = "stored"
FOLLOW_UP_AGENT = "follow_up_agent"
PRE_MEETING_AGENT = "pre_meeting_agent"
SUMMARY_AGENT = "summary_agent"

# Taken from the generator's templates so the two can't drift apart.
GOAL_DURATIONS = tuple(dict.fromkeys(duration for _, duration, _ in GOAL_TEMPLATES))

# Demo "today" from the generator: earlier meetings are history, later ones
# are upcoming. All proposals in the dataset are made around this time.
NOW = MEETING_STATUS_CUTOFF


def iso(value: datetime) -> str:
    """Format a datetime as an ISO 8601 UTC string ending in Z."""
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def readable(value: datetime) -> str:
    """Format a datetime for use in an explanation."""
    return value.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")


def stage_name(stage: str) -> str:
    return stage.replace("_", " ")


def group_by_client(rows: Iterable[Row]) -> dict[UUID, list[Row]]:
    grouped: dict[UUID, list[Row]] = defaultdict(list)
    for row in rows:
        grouped[row["client_id"]].append(row)
    return grouped


def meeting_times(meeting: Row) -> tuple[datetime, datetime]:
    scheduled_range = meeting["scheduled_range"]
    return scheduled_range.lower, scheduled_range.upper


def time_changes(start: datetime, end: datetime) -> Row:
    return {"starts_at": iso(start), "ends_at": iso(end)}


class BaseCaseBuilder:
    """Shared state, selection helpers and side builders for every label."""

    def __init__(self, data: dict[str, list[Row]], seed: int) -> None:
        # Separate stream so the dataset never shifts the generator's values.
        self.random = random.Random(f"orbit-conflict-dataset:{seed}")
        self.proposal_count = 0

        self.clients = data["clients"]
        self.goals_by_client = group_by_client(data["goals"])
        self.notes_by_client = group_by_client(data["notes"])
        self.upcoming_meetings_by_client = group_by_client(
            meeting
            for meeting in data["meetings"]
            if meeting["completion_status"] == "scheduled"
        )
        self.clients_with_meetings = [
            client
            for client in self.clients
            if self.upcoming_meetings_by_client[client["id"]]
        ]
        if not self.clients_with_meetings:
            raise ValueError("Generated data has no upcoming meetings")

        self.used_client_ids: set[UUID] = set()
        self.used_meeting_ids: set[UUID] = set()

    # Selection helpers

    def pick_client(self, *, with_meeting: bool = False) -> Row:
        """Pick a client, preferring ones not used by an earlier case."""
        if with_meeting:
            pool = [c for c in self.clients_with_meetings if self.unused_meetings(c)]
            if not pool:
                raise ValueError("Not enough upcoming meetings for the dataset")
        else:
            pool = self.clients
        unused = [c for c in pool if c["id"] not in self.used_client_ids]
        client = self.random.choice(unused or pool)
        self.used_client_ids.add(client["id"])
        return client

    def unused_meetings(self, client: Row) -> list[Row]:
        return [
            meeting
            for meeting in self.upcoming_meetings_by_client[client["id"]]
            if meeting["id"] not in self.used_meeting_ids
        ]

    def pick_other(self, options: Iterable[str], exclude: set[str]) -> str:
        return self.random.choice([o for o in options if o not in exclude])

    def pick_goal(self, client: Row) -> Row:
        return self.random.choice(self.goals_by_client[client["id"]])

    def pick_note(self, client: Row) -> Row:
        return self.random.choice(self.notes_by_client[client["id"]])

    def pick_meeting(self, client: Row) -> Row:
        """Pick an upcoming meeting that no earlier case has used."""
        meeting = self.random.choice(self.unused_meetings(client))
        self.used_meeting_ids.add(meeting["id"])
        return meeting

    # Side builders

    def stored_side(
        self,
        target_type: str,
        target: Row,
        client: Row,
        values: Row,
        updated_at: datetime,
    ) -> Side:
        return {
            "source": STORED,
            "target_type": target_type,
            "target_id": str(target["id"]),
            "client_id": str(client["id"]),
            "values": values,
            "updated_at": iso(updated_at),
        }

    def proposal_side(
        self,
        *,
        source: str,
        target_type: str,
        client: Row,
        action: str,
        changes: Row,
        proposed_at: datetime,
        target: Row | None = None,
        based_on: datetime | None = None,
        depends_on: Row | None = None,
    ) -> Side:
        self.proposal_count += 1

        # By default an agent read the target's current version.
        if target is not None and based_on is None:
            based_on = target["updated_at"]

        return {
            "proposal_id": f"P-{self.proposal_count:03d}",
            "source": source,
            "target_type": target_type,
            "target_id": None if target is None else str(target["id"]),
            "client_id": str(client["id"]),
            "action": action,
            "changes": changes,
            "based_on_updated_at": None if based_on is None else iso(based_on),
            "proposed_at": iso(proposed_at),
            "depends_on": depends_on,
        }
