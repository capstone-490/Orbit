# Above 50% AI-generated
"""Cases labelled no_conflict: proposals that change different things."""

from datetime import timedelta

from scripts.conflict_dataset.common import (
    FOLLOW_UP_AGENT,
    GOAL_DURATIONS,
    NOW,
    SUMMARY_AGENT,
    BaseCaseBuilder,
    CaseParts,
    meeting_times,
    stage_name,
    time_changes,
)
from scripts.synthetic.generator import (
    GOAL_STATUSES,
    GOAL_TEMPLATES,
    NOTE_TEMPLATES,
    ONBOARDING_STAGES,
)


class NoConflictCases(BaseCaseBuilder):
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
