# Above 50% AI-generated
"""Cases labelled conflict: two proposals that can't both be applied."""

from datetime import timedelta

from scripts.conflict_dataset.common import (
    FOLLOW_UP_AGENT,
    NOW,
    PRE_MEETING_AGENT,
    SUMMARY_AGENT,
    BaseCaseBuilder,
    CaseParts,
    meeting_times,
    readable,
    stage_name,
    time_changes,
)
from scripts.synthetic.generator import GOAL_STATUSES, ONBOARDING_STAGES


class ConflictCases(BaseCaseBuilder):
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
