# Above 50% AI-generated
"""Cases labelled duplicate: the same change proposed twice."""

from datetime import timedelta

from scripts.conflict_dataset.common import (
    FOLLOW_UP_AGENT,
    NOW,
    PRE_MEETING_AGENT,
    SUMMARY_AGENT,
    BaseCaseBuilder,
    CaseParts,
    readable,
    stage_name,
    time_changes,
)
from scripts.synthetic.generator import GOAL_STATUSES, GOAL_TEMPLATES, ONBOARDING_STAGES


class DuplicateCases(BaseCaseBuilder):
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
