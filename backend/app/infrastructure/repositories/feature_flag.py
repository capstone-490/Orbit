# 50% or more AI-generated code
from __future__ import annotations

from typing import cast
from uuid import UUID, uuid7

from sqlalchemy import RowMapping, and_, delete, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.domain.repositories import AbstractFeatureFlagRepository
from app.domain.structs import FeatureFlagOverride, FeatureFlagRecord, FlagTargetType
from app.infrastructure.repositories.helpers import BaseSqlAlchemyRepository
from app.infrastructure.tables import feature_flag_overrides_table as ffo
from app.infrastructure.tables import feature_flags_table as ff


class SqlAlchemyFeatureFlagRepository(
    BaseSqlAlchemyRepository, AbstractFeatureFlagRepository
):
    async def get_all(self) -> dict[str, bool]:
        rows = (
            await self._session.execute(
                select(ff.c.name, ff.c.enabled).order_by(ff.c.name.asc())
            )
        ).all()
        return {str(name): bool(enabled) for name, enabled in rows}

    async def get_all_records(self) -> list[FeatureFlagRecord]:
        stmt = select(
            ff.c.name,
            ff.c.enabled,
            ff.c.rollout_percent,
            ff.c.salt,
            ff.c.description,
            ff.c.updated_by,
        ).order_by(ff.c.name.asc())
        return [self._row_to_record(row) for row in await self._all(stmt)]

    async def get_by_name(self, name: str) -> FeatureFlagRecord | None:
        stmt = select(
            ff.c.name,
            ff.c.enabled,
            ff.c.rollout_percent,
            ff.c.salt,
            ff.c.description,
            ff.c.updated_by,
        ).where(ff.c.name == name)
        row = await self._first(stmt)
        return self._row_to_record(row) if row is not None else None

    async def get_overrides_for_subject(
        self,
        *,
        organization_id: UUID | None = None,
        identity_id: UUID | None = None,
        flag_name: str | None = None,
    ) -> list[FeatureFlagOverride]:
        target_filters = []
        if organization_id is not None:
            target_filters.append(
                and_(
                    ffo.c.target_type == "organization",
                    ffo.c.target_id == organization_id,
                )
            )
        if identity_id is not None:
            target_filters.append(
                and_(
                    ffo.c.target_type == "identity",
                    ffo.c.target_id == identity_id,
                )
            )
        if not target_filters:
            return []

        stmt = select(ffo).where(or_(*target_filters))
        if flag_name is not None:
            stmt = stmt.where(ffo.c.flag_name == flag_name)

        return [self._row_to_override(row) for row in await self._all(stmt)]

    async def seed_missing(self, flags: list[dict]) -> int:
        """Batch-inserts flags from config if absent; preserves existing DB values."""
        if not flags:
            return 0
        payload = []
        for flag in flags:
            enabled = bool(flag.get("enabled", False))
            raw_rollout = flag.get("rollout_percent")
            rollout = (
                int(raw_rollout) if raw_rollout is not None else (100 if enabled else 0)
            )
            payload.append(
                {
                    "name": flag["name"],
                    "enabled": enabled,
                    "rollout_percent": rollout,
                    "salt": str(flag.get("salt") or ""),
                    "description": flag.get("description"),
                    "updated_by": flag.get("updated_by"),
                }
            )
        stmt = (
            pg_insert(ff)
            .values(payload)
            .on_conflict_do_nothing(index_elements=[ff.c.name])
            .returning(ff.c.name)
        )
        return len((await self._session.execute(stmt)).all())

    async def set_enabled(
        self,
        name: str,
        enabled: bool,
        *,
        rollout_percent: int | None = None,
        salt: str | None = None,
        description: str | None = None,
        updated_by: str | None = None,
    ) -> None:
        resolved_rollout = (
            rollout_percent if rollout_percent is not None else (100 if enabled else 0)
        )
        update_values: dict[str, object] = {"enabled": enabled}
        if rollout_percent is not None:
            update_values["rollout_percent"] = rollout_percent
        elif enabled:
            update_values["rollout_percent"] = 100
        if salt is not None:
            update_values["salt"] = salt
        if description is not None:
            update_values["description"] = description
        if updated_by is not None:
            update_values["updated_by"] = updated_by

        stmt = (
            pg_insert(ff)
            .values(
                name=name,
                enabled=enabled,
                rollout_percent=resolved_rollout,
                salt=salt if salt is not None else "",
                description=description,
                updated_by=updated_by,
            )
            .on_conflict_do_update(index_elements=[ff.c.name], set_=update_values)
        )
        await self._session.execute(stmt)

    async def set_override(
        self,
        flag_name: str,
        *,
        target_type: FlagTargetType,
        target_id: UUID,
        enabled: bool,
        reason: str | None = None,
        updated_by: str | None = None,
    ) -> None:
        update_values: dict[str, object] = {"enabled": enabled}
        if reason is not None:
            update_values["reason"] = reason
        if updated_by is not None:
            update_values["updated_by"] = updated_by

        stmt = (
            pg_insert(ffo)
            .values(
                id=uuid7(),
                flag_name=flag_name,
                target_type=target_type,
                target_id=target_id,
                enabled=enabled,
                reason=reason,
                updated_by=updated_by,
            )
            .on_conflict_do_update(
                index_elements=[ffo.c.flag_name, ffo.c.target_type, ffo.c.target_id],
                set_=update_values,
            )
        )
        await self._session.execute(stmt)

    async def delete_override(
        self,
        flag_name: str,
        *,
        target_type: FlagTargetType,
        target_id: UUID,
    ) -> bool:
        stmt = (
            delete(ffo)
            .where(
                ffo.c.flag_name == flag_name,
                ffo.c.target_type == target_type,
                ffo.c.target_id == target_id,
            )
            .returning(ffo.c.id)
        )
        return (await self._scalar_one_or_none(stmt)) is not None

    @staticmethod
    def _row_to_record(row: RowMapping) -> FeatureFlagRecord:
        return FeatureFlagRecord(
            name=str(row["name"]),
            enabled=bool(row["enabled"]),
            rollout_percent=int(row["rollout_percent"]),
            salt=str(row["salt"] or ""),
            description=row["description"],
            updated_by=row["updated_by"],
        )

    @staticmethod
    def _row_to_override(row: RowMapping) -> FeatureFlagOverride:
        return FeatureFlagOverride(
            id=row["id"],
            flag_name=str(row["flag_name"]),
            target_type=cast(FlagTargetType, str(row["target_type"])),
            target_id=row["target_id"],
            enabled=bool(row["enabled"]),
            reason=row["reason"],
            updated_by=row["updated_by"],
        )
