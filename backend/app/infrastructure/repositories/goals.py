from __future__ import annotations

from uuid import UUID

from sqlalchemy import RowMapping, case, insert, select, update

from app.domain.entities import ClientGoal, GoalTypeOption
from app.domain.enums import GoalDuration, GoalStatus
from app.domain.repositories import AbstractGoalRepository
from app.infrastructure.repositories.helpers import (
    BaseSqlAlchemyRepository,
    enum_or_none,
    subscription_pk_where,
)
from app.infrastructure.tables import goal_types_table as gt
from app.infrastructure.tables import goals_table as g


def _duration_order(col):
    return case(
        (col == GoalDuration.SHORT_TERM.value, 1),
        (col == GoalDuration.MEDIUM_TERM.value, 2),
        (col == GoalDuration.LONG_TERM.value, 3),
        else_=4,
    )


class SqlAlchemyGoalRepository(BaseSqlAlchemyRepository, AbstractGoalRepository):
    async def list_goal_types(self) -> list[GoalTypeOption]:
        stmt = select(gt.c.code, gt.c.name, gt.c.duration, gt.c.category).order_by(
            _duration_order(gt.c.duration),
            gt.c.name.asc(),
        )
        return [
            GoalTypeOption(
                code=str(row["code"]),
                name=str(row["name"]),
                duration=GoalDuration(str(row["duration"])),
                category=str(row["category"]),
            )
            for row in await self._all(stmt)
        ]

    async def list_by_client(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        client_id: UUID,
    ) -> list[ClientGoal]:
        stmt = (
            select(g)
            .where(
                g.c.organization_id == organization_id,
                g.c.subscription_id == subscription_id,
                g.c.client_id == client_id,
                g.c.status != GoalStatus.DELETED.value,
                g.c.deleted_at.is_(None),
            )
            .order_by(_duration_order(g.c.duration), g.c.id.asc())
        )
        return [self._row_to_entity(row) for row in await self._all(stmt)]

    async def get_by_id(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        client_id: UUID,
        goal_id: UUID,
        *,
        for_update: bool = False,
    ) -> ClientGoal | None:
        stmt = select(g).where(
            subscription_pk_where(g, organization_id, subscription_id, goal_id),
            g.c.client_id == client_id,
            g.c.status != GoalStatus.DELETED.value,
            g.c.deleted_at.is_(None),
        )
        if for_update:
            stmt = stmt.with_for_update()
        row = await self._first(stmt)
        return self._row_to_entity(row) if row is not None else None

    async def add_many(self, goals: list[ClientGoal]) -> None:
        if not goals:
            return
        stmt = (
            insert(g)
            .values(
                [
                    {
                        "id": goal.id,
                        "organization_id": goal.organization_id,
                        "subscription_id": goal.subscription_id,
                        "client_id": goal.client_id,
                        "name": goal.name,
                        "duration": (
                            goal.duration.value if goal.duration is not None else None
                        ),
                        "goal_type": goal.goal_type,
                        "category": goal.category,
                        "status": goal.status.value,
                        "deleted_at": goal.deleted_at,
                    }
                    for goal in goals
                ]
            )
            .returning(g.c.id, g.c.created_at, g.c.updated_at)
        )
        rows = await self._all(stmt)
        by_id = {row["id"]: row for row in rows}
        for goal in goals:
            row = by_id.get(goal.id)
            if row is not None:
                goal.created_at = row["created_at"]
                goal.updated_at = row["updated_at"]

    async def save(self, goal: ClientGoal) -> None:
        stmt = (
            update(g)
            .where(
                subscription_pk_where(
                    g, goal.organization_id, goal.subscription_id, goal.id
                ),
                g.c.client_id == goal.client_id,
            )
            .values(
                name=goal.name,
                duration=goal.duration.value if goal.duration is not None else None,
                goal_type=goal.goal_type,
                category=goal.category,
                status=goal.status.value,
                deleted_at=goal.deleted_at,
            )
            .returning(g.c.updated_at)
        )
        row = await self._first(stmt)
        if row is not None:
            goal.updated_at = row["updated_at"]

    @staticmethod
    def _row_to_entity(row: RowMapping) -> ClientGoal:
        return ClientGoal(
            id=row["id"],
            organization_id=row["organization_id"],
            subscription_id=row["subscription_id"],
            client_id=row["client_id"],
            name=str(row["name"]),
            duration=enum_or_none(GoalDuration, row["duration"]),
            goal_type=row["goal_type"],
            category=row["category"],
            status=GoalStatus(str(row["status"])),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            deleted_at=row["deleted_at"],
        )
