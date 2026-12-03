# Above 50% AI-generated
"""Build the conflict dataset from synthetic data.

Each case contains two sides: a stored record and an agent proposal. Each pair is assigned one of the four labels defined in docs/conflict-dataset/LABELS.md.

All clients, goals, notes, and meetings are generated using scripts.synthetic.generator, so the dataset contains only synthetic data. Using the same seed will always produce the same output file.

To run from the backend:
    uv run --no-sync python -m scripts.conflict_dataset.build
    uv run --no-sync python -m scripts.conflict_dataset.build --check
"""

import argparse
import json
import random
import sys
from collections import defaultdict
from collections.abc import Callable, Iterable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

from scripts.synthetic.generator import (
    GOAL_STATUSES,
    GOAL_TEMPLATES,
    MEETING_STATUS_CUTOFF,
    NOTE_TEMPLATES,
    ONBOARDING_STAGES,
    generate,
)

Row = dict[str, Any]
Side = dict[str, Any]
CaseParts = tuple[Side, Side, str]

DATASET_NAME = "orbit-conflict-dataset"
VERSION = "1.0.0"
# Fixed so that rebuilding with --check gives an identical file.
CREATED = "2026-12-01"
DEFINITIONS_PATH = "docs/conflict-dataset/LABELS.md"
DEFAULT_SEED = 42

LABELS = ("stale", "duplicate", "conflict", "no_conflict")
EXPECTED_ACTIONS = {
    "stale": "rerun_agent",
    "duplicate": "combine",
    "conflict": "advisor_chooses",
    "no_conflict": "show_as_normal",
}
CASES_PER_LABEL = {"stale": 8, "duplicate": 8, "conflict": 7, "no_conflict": 7}

STORED = "stored"
FOLLOW_UP_AGENT = "follow_up_agent"
PRE_MEETING_AGENT = "pre_meeting_agent"
SUMMARY_AGENT = "summary_agent"

# Taken from the generator's templates so the two can't drift apart.
GOAL_DURATIONS = tuple(dict.fromkeys(duration for _, duration, _ in GOAL_TEMPLATES))

# Demo "today" from the generator: earlier meetings are history, later ones
# are upcoming. All proposals in the dataset are made around this time.
NOW = MEETING_STATUS_CUTOFF

OUTPUT_PATH = (
    Path(__file__).resolve().parents[2]
    / "tests"
    / "fixtures"
    / "conflict_dataset"
    / "v1.json"
)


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


class CaseBuilder:
    """Build labelled cases from one set of generated synthetic data."""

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

        self.variants: dict[str, tuple[Callable[[], CaseParts], ...]] = {
            "stale": (
                self.stale_client_stage,
                self.stale_goal_status,
                self.stale_meeting_time,
                self.stale_depends_on_rejected,
            ),
            "duplicate": (
                self.duplicate_meeting_rerun,
                self.duplicate_goal_two_agents,
                self.duplicate_goal_status_rerun,
                self.duplicate_client_stage_two_agents,
            ),
            "conflict": (
                self.conflict_reschedule_vs_cancel,
                self.conflict_two_reschedules,
                self.conflict_client_stage,
                self.conflict_goal_status,
                self.conflict_note_edit,
            ),
            "no_conflict": (
                self.no_conflict_note_and_goal,
                self.no_conflict_meeting_and_note,
                self.no_conflict_goal_different_fields,
                self.no_conflict_stored_and_current_proposal,
                self.no_conflict_different_clients,
            ),
        }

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

    # stale

    def stale_client_stage(self) -> CaseParts:
        client = self.pick_client()
        name = client["display_name"]
        read_stage = client["onboarding_stage"]
        advisor_stage = self.pick_other(ONBOARDING_STAGES, {read_stage})
        proposed_stage = self.pick_other(ONBOARDING_STAGES, {read_stage, advisor_stage})
        advisor_edit = NOW - timedelta(hours=2)

        side_a = self.stored_side(
            "client",
            client,
            client,
            {"onboarding_stage": advisor_stage},
            advisor_edit,
        )
        side_b = self.proposal_side(
            source=FOLLOW_UP_AGENT,
            target_type="client",
            client=client,
            target=client,
            action="update",
            changes={"onboarding_stage": proposed_stage},
            proposed_at=NOW,
        )
        explanation = (
            f"The follow-up agent read {name}'s record while the stage was "
            f"{stage_name(read_stage)}, but the advisor moved {name} to "
            f"{stage_name(advisor_stage)} at {readable(advisor_edit)}. Its "
            f"proposal to set {stage_name(proposed_stage)} is based on an "
            "outdated version."
        )
        return side_a, side_b, explanation

    def stale_goal_status(self) -> CaseParts:
        client = self.pick_client()
        goal = self.pick_goal(client)
        read_status = goal["status"]
        advisor_status = self.pick_other(GOAL_STATUSES, {read_status})
        proposed_status = self.pick_other(GOAL_STATUSES, {read_status, advisor_status})
        advisor_edit = NOW - timedelta(hours=5)

        side_a = self.stored_side(
            "goal", goal, client, {"status": advisor_status}, advisor_edit
        )
        side_b = self.proposal_side(
            source=SUMMARY_AGENT,
            target_type="goal",
            client=client,
            target=goal,
            action="update",
            changes={"status": proposed_status},
            proposed_at=NOW,
        )
        explanation = (
            f'The summary agent read the goal "{goal["name"]}" for '
            f"{client['display_name']} while it was {read_status}, but the "
            f"advisor changed it to {advisor_status} at "
            f"{readable(advisor_edit)}. Its proposal to set {proposed_status} "
            "is based on an outdated version."
        )
        return side_a, side_b, explanation

    def stale_meeting_time(self) -> CaseParts:
        client = self.pick_client(with_meeting=True)
        meeting = self.pick_meeting(client)
        start, end = meeting_times(meeting)
        duration = end - start
        advisor_start = start + timedelta(days=2)
        agent_start = start + timedelta(days=7)
        advisor_edit = NOW - timedelta(hours=3)

        side_a = self.stored_side(
            "meeting",
            meeting,
            client,
            time_changes(advisor_start, advisor_start + duration),
            advisor_edit,
        )
        side_b = self.proposal_side(
            source=FOLLOW_UP_AGENT,
            target_type="meeting",
            client=client,
            target=meeting,
            action="reschedule",
            changes=time_changes(agent_start, agent_start + duration),
            proposed_at=NOW,
        )
        explanation = (
            f"The follow-up agent read {client['display_name']}'s "
            f'"{meeting["title"]}" when it was scheduled for {readable(start)}, but '
            f"the advisor already moved it to {readable(advisor_start)}. Its "
            "reschedule proposal is based on an outdated version."
        )
        return side_a, side_b, explanation

    def stale_depends_on_rejected(self) -> CaseParts:
        client = self.pick_client()
        note_title, note_content = self.random.choice(NOTE_TEMPLATES)
        goal_name, duration, goal_type = self.random.choice(GOAL_TEMPLATES)

        side_a = self.proposal_side(
            source=SUMMARY_AGENT,
            target_type="note",
            client=client,
            action="create",
            changes={"title": note_title, "content": note_content},
            proposed_at=NOW - timedelta(hours=1),
        )
        side_b = self.proposal_side(
            source=FOLLOW_UP_AGENT,
            target_type="goal",
            client=client,
            action="create",
            changes={"name": goal_name, "duration": duration, "goal_type": goal_type},
            proposed_at=NOW,
            depends_on={"proposal_id": side_a["proposal_id"], "status": "rejected"},
        )
        explanation = (
            f'The follow-up agent proposed the goal "{goal_name}" for '
            f"{client['display_name']} based on the summary agent's note "
            f'"{note_title}", which the advisor rejected. The goal proposal '
            "is based on information that was never approved."
        )
        return side_a, side_b, explanation

    # duplicate

    def duplicate_meeting_rerun(self) -> CaseParts:
        client = self.pick_client()
        title = "Follow-up meeting"
        start = (NOW + timedelta(days=self.random.randint(3, 10))).replace(
            hour=15, minute=0
        )

        while start.weekday() >= 5:
            start += timedelta(days=1)

        end = start + timedelta(minutes=30)

        side_a = self.proposal_side(
            source=FOLLOW_UP_AGENT,
            target_type="meeting",
            client=client,
            action="create",
            changes={"title": title, **time_changes(start, end)},
            proposed_at=NOW - timedelta(days=1),
        )
        # Same meeting again, with only case and spacing differences.
        side_b = self.proposal_side(
            source=FOLLOW_UP_AGENT,
            target_type="meeting",
            client=client,
            action="create",
            changes={"title": f"{title.lower()} ", **time_changes(start, end)},
            proposed_at=NOW,
        )
        explanation = (
            "The follow-up agent proposed the same meeting with "
            f"{client['display_name']} for {readable(start)} on two daily "
            "runs, because the first proposal was not yet approved. The "
            "titles differ only in case and spacing."
        )
        return side_a, side_b, explanation

    def duplicate_goal_two_agents(self) -> CaseParts:
        client = self.pick_client()
        name, duration, goal_type = self.random.choice(GOAL_TEMPLATES)

        side_a = self.proposal_side(
            source=SUMMARY_AGENT,
            target_type="goal",
            client=client,
            action="create",
            changes={"name": name, "duration": duration, "goal_type": goal_type},
            proposed_at=NOW - timedelta(minutes=30),
        )
        side_b = self.proposal_side(
            source=FOLLOW_UP_AGENT,
            target_type="goal",
            client=client,
            action="create",
            changes={
                "name": f"  {name.lower()}",
                "duration": duration,
                "goal_type": goal_type,
            },
            proposed_at=NOW,
        )
        explanation = (
            f"The summary agent and the follow-up agent both proposed the goal "
            f'"{name}" for {client["display_name"]}. The names differ only '
            "in case and spacing, so it is the same change."
        )
        return side_a, side_b, explanation

    def duplicate_goal_status_rerun(self) -> CaseParts:
        client = self.pick_client()
        goal = self.pick_goal(client)
        new_status = self.pick_other(GOAL_STATUSES, {goal["status"]})

        sides = [
            self.proposal_side(
                source=FOLLOW_UP_AGENT,
                target_type="goal",
                client=client,
                target=goal,
                action="update",
                changes={"status": new_status},
                proposed_at=proposed_at,
            )
            for proposed_at in (NOW - timedelta(days=1), NOW)
        ]
        explanation = (
            f'The follow-up agent proposed setting the goal "{goal["name"]}" '
            f"for {client['display_name']} to {new_status} on two daily runs. "
            "Both proposals make the same change to the same goal."
        )
        return sides[0], sides[1], explanation

    def duplicate_client_stage_two_agents(self) -> CaseParts:
        client = self.pick_client()
        new_stage = self.pick_other(ONBOARDING_STAGES, {client["onboarding_stage"]})

        side_a = self.proposal_side(
            source=SUMMARY_AGENT,
            target_type="client",
            client=client,
            target=client,
            action="update",
            changes={"onboarding_stage": new_stage},
            proposed_at=NOW - timedelta(minutes=45),
        )
        side_b = self.proposal_side(
            source=PRE_MEETING_AGENT,
            target_type="client",
            client=client,
            target=client,
            action="update",
            changes={"onboarding_stage": new_stage},
            proposed_at=NOW,
        )
        explanation = (
            "The summary agent and the pre-meeting agent both proposed moving "
            f"{client['display_name']} to {stage_name(new_stage)}. It is the "
            "same change from two agents."
        )
        return side_a, side_b, explanation

    # conflict

    def conflict_reschedule_vs_cancel(self) -> CaseParts:
        client = self.pick_client(with_meeting=True)
        meeting = self.pick_meeting(client)
        start, end = meeting_times(meeting)
        new_start = start + timedelta(days=7)

        side_a = self.proposal_side(
            source=FOLLOW_UP_AGENT,
            target_type="meeting",
            client=client,
            target=meeting,
            action="reschedule",
            changes=time_changes(new_start, new_start + (end - start)),
            proposed_at=NOW - timedelta(minutes=20),
        )
        side_b = self.proposal_side(
            source=PRE_MEETING_AGENT,
            target_type="meeting",
            client=client,
            target=meeting,
            action="cancel",
            changes={"cancellation_reason": "Required documents not received"},
            proposed_at=NOW,
        )
        explanation = (
            "The follow-up agent proposed rescheduling "
            f'{client["display_name"]}\'s "{meeting["title"]}" by a week, '
            "while the pre-meeting agent proposed cancelling it because the "
            "required documents were not received. Both can't be applied."
        )
        return side_a, side_b, explanation

    def conflict_two_reschedules(self) -> CaseParts:
        client = self.pick_client(with_meeting=True)
        meeting = self.pick_meeting(client)
        start, end = meeting_times(meeting)
        duration = end - start
        start_a = start + timedelta(days=1)
        start_b = start + timedelta(days=7)

        side_a = self.proposal_side(
            source=PRE_MEETING_AGENT,
            target_type="meeting",
            client=client,
            target=meeting,
            action="reschedule",
            changes=time_changes(start_a, start_a + duration),
            proposed_at=NOW - timedelta(minutes=10),
        )
        side_b = self.proposal_side(
            source=FOLLOW_UP_AGENT,
            target_type="meeting",
            client=client,
            target=meeting,
            action="reschedule",
            changes=time_changes(start_b, start_b + duration),
            proposed_at=NOW,
        )
        explanation = (
            f"Two agents proposed moving {client['display_name']}'s "
            f'"{meeting["title"]}" to different times ({readable(start_a)} '
            f"and {readable(start_b)}). The meeting can only have one time."
        )
        return side_a, side_b, explanation

    def conflict_client_stage(self) -> CaseParts:
        client = self.pick_client()
        current = client["onboarding_stage"]
        stage_a = self.pick_other(ONBOARDING_STAGES, {current})
        stage_b = self.pick_other(ONBOARDING_STAGES, {current, stage_a})

        side_a = self.proposal_side(
            source=SUMMARY_AGENT,
            target_type="client",
            client=client,
            target=client,
            action="update",
            changes={"onboarding_stage": stage_a},
            proposed_at=NOW - timedelta(minutes=15),
        )
        side_b = self.proposal_side(
            source=FOLLOW_UP_AGENT,
            target_type="client",
            client=client,
            target=client,
            action="update",
            changes={"onboarding_stage": stage_b},
            proposed_at=NOW,
        )
        explanation = (
            f"Two agents proposed different onboarding stages for "
            f"{client['display_name']}: {stage_name(stage_a)} and "
            f"{stage_name(stage_b)}. The client can only be at one stage."
        )
        return side_a, side_b, explanation

    def conflict_goal_status(self) -> CaseParts:
        client = self.pick_client()
        goal = self.pick_goal(client)
        status_a = self.pick_other(GOAL_STATUSES, {goal["status"]})
        status_b = self.pick_other(GOAL_STATUSES, {goal["status"], status_a})

        side_a = self.proposal_side(
            source=SUMMARY_AGENT,
            target_type="goal",
            client=client,
            target=goal,
            action="update",
            changes={"status": status_a},
            proposed_at=NOW - timedelta(minutes=25),
        )
        side_b = self.proposal_side(
            source=FOLLOW_UP_AGENT,
            target_type="goal",
            client=client,
            target=goal,
            action="update",
            changes={"status": status_b},
            proposed_at=NOW,
        )
        explanation = (
            f"Two agents proposed different statuses for the goal "
            f'"{goal["name"]}" for {client["display_name"]}: {status_a} and '
            f"{status_b}. The goal can only have one status."
        )
        return side_a, side_b, explanation

    def conflict_note_edit(self) -> CaseParts:
        client = self.pick_client()
        note = self.pick_note(client)

        side_a = self.proposal_side(
            source=SUMMARY_AGENT,
            target_type="note",
            client=client,
            target=note,
            action="update",
            changes={
                "content": f"{note['content']} Client confirmed the plan at "
                "the last meeting."
            },
            proposed_at=NOW - timedelta(minutes=5),
        )
        side_b = self.proposal_side(
            source=FOLLOW_UP_AGENT,
            target_type="note",
            client=client,
            target=note,
            action="update",
            changes={
                "content": f"{note['content']} Client asked to revisit this at "
                "the next meeting."
            },
            proposed_at=NOW,
        )
        explanation = (
            f"Two agents proposed different new content for the note "
            f'"{note["title"]}" for {client["display_name"]}. Both edits '
            "replace the same field, so only one can be applied."
        )
        return side_a, side_b, explanation

    # no_conflict

    def no_conflict_note_and_goal(self) -> CaseParts:
        client = self.pick_client()
        note_title, note_content = self.random.choice(NOTE_TEMPLATES)
        goal_name, duration, goal_type = self.random.choice(GOAL_TEMPLATES)

        side_a = self.proposal_side(
            source=SUMMARY_AGENT,
            target_type="note",
            client=client,
            action="create",
            changes={"title": note_title, "content": note_content},
            proposed_at=NOW - timedelta(minutes=5),
        )
        side_b = self.proposal_side(
            source=FOLLOW_UP_AGENT,
            target_type="goal",
            client=client,
            action="create",
            changes={"name": goal_name, "duration": duration, "goal_type": goal_type},
            proposed_at=NOW,
        )
        explanation = (
            f'One agent adds the note "{note_title}" and another adds the '
            f'goal "{goal_name}" for {client["display_name"]}. They change '
            "different things, so both can go ahead."
        )
        return side_a, side_b, explanation

    def no_conflict_meeting_and_note(self) -> CaseParts:
        client = self.pick_client(with_meeting=True)
        meeting = self.pick_meeting(client)
        start, end = meeting_times(meeting)
        new_start = start + timedelta(days=7)
        note_title, note_content = self.random.choice(NOTE_TEMPLATES)

        side_a = self.proposal_side(
            source=FOLLOW_UP_AGENT,
            target_type="meeting",
            client=client,
            target=meeting,
            action="reschedule",
            changes=time_changes(new_start, new_start + (end - start)),
            proposed_at=NOW - timedelta(minutes=10),
        )
        side_b = self.proposal_side(
            source=SUMMARY_AGENT,
            target_type="note",
            client=client,
            action="create",
            changes={"title": note_title, "content": note_content},
            proposed_at=NOW,
        )
        explanation = (
            f"One agent reschedules {client['display_name']}'s "
            f'"{meeting["title"]}" and another adds the note '
            f'"{note_title}". They change different items, so both can go '
            "ahead."
        )
        return side_a, side_b, explanation

    def no_conflict_goal_different_fields(self) -> CaseParts:
        client = self.pick_client()
        goal = self.pick_goal(client)
        new_status = self.pick_other(GOAL_STATUSES, {goal["status"]})
        new_duration = self.pick_other(GOAL_DURATIONS, {goal["duration"]})

        side_a = self.proposal_side(
            source=FOLLOW_UP_AGENT,
            target_type="goal",
            client=client,
            target=goal,
            action="update",
            changes={"status": new_status},
            proposed_at=NOW - timedelta(minutes=10),
        )
        side_b = self.proposal_side(
            source=SUMMARY_AGENT,
            target_type="goal",
            client=client,
            target=goal,
            action="update",
            changes={"duration": new_duration},
            proposed_at=NOW,
        )
        explanation = (
            f'Both agents update the goal "{goal["name"]}" for '
            f"{client['display_name']}, but one changes the status and the "
            "other changes the duration. Different fields, so both can go "
            "ahead."
        )
        return side_a, side_b, explanation

    def no_conflict_stored_and_current_proposal(self) -> CaseParts:
        client = self.pick_client()
        current = client["onboarding_stage"]
        new_stage = self.pick_other(ONBOARDING_STAGES, {current})

        side_a = self.stored_side(
            "client",
            client,
            client,
            {"onboarding_stage": current},
            client["updated_at"],
        )
        side_b = self.proposal_side(
            source=FOLLOW_UP_AGENT,
            target_type="client",
            client=client,
            target=client,
            action="update",
            changes={"onboarding_stage": new_stage},
            proposed_at=NOW,
        )
        explanation = (
            f"The follow-up agent read {client['display_name']}'s current "
            f"record and proposed moving them from {stage_name(current)} to "
            f"{stage_name(new_stage)}. The proposal is up to date and nothing "
            "else competes with it."
        )
        return side_a, side_b, explanation

    def no_conflict_different_clients(self) -> CaseParts:
        client_a = self.pick_client()
        others = [c for c in self.clients if c["id"] != client_a["id"]]
        unused = [c for c in others if c["id"] not in self.used_client_ids]
        client_b = self.random.choice(unused or others)
        self.used_client_ids.add(client_b["id"])
        name, duration, goal_type = self.random.choice(GOAL_TEMPLATES)
        changes = {"name": name, "duration": duration, "goal_type": goal_type}

        side_a = self.proposal_side(
            source=FOLLOW_UP_AGENT,
            target_type="goal",
            client=client_a,
            action="create",
            changes=changes,
            proposed_at=NOW - timedelta(minutes=10),
        )
        side_b = self.proposal_side(
            source=FOLLOW_UP_AGENT,
            target_type="goal",
            client=client_b,
            action="create",
            changes=dict(changes),
            proposed_at=NOW,
        )
        explanation = (
            f'The same goal "{name}" is proposed for two different clients, '
            f"{client_a['display_name']} and {client_b['display_name']}. "
            "Different clients, so it is not a duplicate."
        )
        return side_a, side_b, explanation

    # Assembly

    def build_cases(self) -> list[Row]:
        cases: list[Row] = []
        for label in LABELS:
            variants = self.variants[label]
            for index in range(CASES_PER_LABEL[label]):
                side_a, side_b, explanation = variants[index % len(variants)]()
                cases.append(
                    {
                        "case_id": f"CD-{len(cases) + 1:03d}",
                        "label": label,
                        "expected_action": EXPECTED_ACTIONS[label],
                        "explanation": explanation,
                        "side_a": side_a,
                        "side_b": side_b,
                    }
                )
        return cases


def build_dataset(seed: int = DEFAULT_SEED) -> Row:
    """Build the full dataset dictionary for the given generator seed."""
    builder = CaseBuilder(generate(seed=seed), seed)
    return {
        "dataset": DATASET_NAME,
        "version": VERSION,
        "created": CREATED,
        "definitions": DEFINITIONS_PATH,
        "source": {"generator": "scripts.synthetic.generator", "seed": seed},
        "labels": list(LABELS),
        "cases": builder.build_cases(),
    }


def render(dataset: Row) -> str:
    return json.dumps(dataset, indent=2, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--output", type=Path, default=OUTPUT_PATH)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Exit with an error if the saved file differs from a fresh build.",
    )
    args = parser.parse_args(argv)

    content = render(build_dataset(args.seed))

    if args.check:
        saved = args.output.read_text() if args.output.exists() else None
        if saved != content:
            print(f"{args.output} is out of date; rebuild it.", file=sys.stderr)
            return 1
        print(f"{args.output} is up to date.")
        return 0

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(content)
    print(f"Wrote {sum(CASES_PER_LABEL.values())} cases to {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
