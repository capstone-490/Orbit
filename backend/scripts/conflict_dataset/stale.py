# Above 50% AI-generated
"""Cases labelled stale: a proposal based on outdated or unapproved data."""

from datetime import timedelta

from scripts.conflict_dataset.common import (
    FOLLOW_UP_AGENT,
    NOW,
    SUMMARY_AGENT,
    BaseCaseBuilder,
    CaseParts,
    meeting_times,
    readable,
    stage_name,
    time_changes,
)
from scripts.synthetic.generator import (
    GOAL_STATUSES,
    GOAL_TEMPLATES,
    NOTE_TEMPLATES,
    ONBOARDING_STAGES,
)


class StaleCases(BaseCaseBuilder):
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
