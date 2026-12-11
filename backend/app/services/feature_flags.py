# 50% or more AI-generated code
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import TypedDict
from uuid import UUID

from anyio import Path as AsyncPath

from app.core.config import settings
from app.domain.exceptions import ResourceNotFoundError, ValidationDomainError
from app.domain.structs import (
    FeatureFlagOverride,
    FeatureFlagRecord,
    FlagEvaluation,
    FlagTargetType,
)
from app.domain.uow import AbstractUnitOfWork

TRUE_VALUES = {"1", "true", "yes", "on"}
FLAG_NAME_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,126}$")
VALID_TARGET_TYPES: tuple[FlagTargetType, ...] = ("organization", "identity")
MAX_SALT_LENGTH = 64


def validate_flag_name(name: str) -> str:
    clean = name.strip()
    if not FLAG_NAME_PATTERN.fullmatch(clean):
        raise ValidationDomainError(
            f"Invalid feature flag name '{name}': must match ^[a-z0-9][a-z0-9_-]{{0,126}}$."
        )
    return clean


def parse_env_overrides(raw: str | None = None) -> dict[str, bool]:
    """Optional dev override via FEATURE_FLAG_OVERRIDES='use_v2_workspace=true'."""
    value = raw if raw is not None else os.getenv("FEATURE_FLAG_OVERRIDES", "")
    overrides: dict[str, bool] = {}
    for entry in value.split(","):
        if "=" not in entry:
            continue
        name, flag_val = entry.split("=", 1)
        clean_name = name.strip()
        if clean_name:
            overrides[clean_name] = flag_val.strip().lower() in TRUE_VALUES
    return overrides


def parse_rollout_overrides(raw: str | None = None) -> dict[str, int]:
    """Optional dev A/B rollout override via FEATURE_FLAG_ROLLOUT_OVERRIDES='demo-ab=50'."""
    value = raw if raw is not None else os.getenv("FEATURE_FLAG_ROLLOUT_OVERRIDES", "")
    overrides: dict[str, int] = {}
    for entry in value.split(","):
        if "=" not in entry:
            continue
        name, raw_pct = entry.split("=", 1)
        clean_name = name.strip()
        clean_pct = raw_pct.strip()
        if clean_name and clean_pct.isdigit():
            pct = int(clean_pct)
            if 0 <= pct <= 100:
                overrides[clean_name] = pct
    return overrides


def compute_bucket(flag_name: str, subject_key: str, *, salt: str = "") -> int:
    """Deterministic salted hash mapping (flag_name, salt, subject_key) uniformly to [0, 99]."""
    raw_key = (
        f"{flag_name}:{salt}:{subject_key}" if salt else f"{flag_name}:{subject_key}"
    )
    digest = hashlib.sha256(raw_key.encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") % 100


def evaluate_record(
    record: FeatureFlagRecord | None,
    *,
    flag_name: str,
    subject_key: str | None,
    identity_override: bool | None = None,
    organization_override: bool | None = None,
) -> FlagEvaluation:
    """
    Precedence:
    1. Missing record or enabled=False -> global kill switch ("A", False)
    2. identity_override               -> explicit per-user targeting
    3. organization_override           -> explicit per-tenant targeting
    4. rollout_percent                 -> salted deterministic bucket
    """
    if record is None or not record.enabled:
        return FlagEvaluation(name=flag_name, enabled=False, variant="A")

    if identity_override is not None:
        return FlagEvaluation(
            name=flag_name,
            enabled=identity_override,
            variant="B" if identity_override else "A",
        )

    if organization_override is not None:
        return FlagEvaluation(
            name=flag_name,
            enabled=organization_override,
            variant="B" if organization_override else "A",
        )

    if record.rollout_percent <= 0:
        return FlagEvaluation(name=flag_name, enabled=False, variant="A")
    if record.rollout_percent >= 100:
        return FlagEvaluation(name=flag_name, enabled=True, variant="B")
    if not subject_key:
        return FlagEvaluation(name=flag_name, enabled=False, variant="A")

    in_treatment = (
        compute_bucket(flag_name, subject_key, salt=record.salt)
        < record.rollout_percent
    )
    return FlagEvaluation(
        name=flag_name,
        enabled=in_treatment,
        variant="B" if in_treatment else "A",
    )


def _index_overrides(
    overrides: list[FeatureFlagOverride],
) -> tuple[dict[str, bool], dict[str, bool]]:
    identity_map: dict[str, bool] = {}
    org_map: dict[str, bool] = {}
    for ov in overrides:
        if ov.target_type == "identity":
            identity_map[ov.flag_name] = ov.enabled
        elif ov.target_type == "organization":
            org_map[ov.flag_name] = ov.enabled
    return identity_map, org_map


class _SetEnabledKwargs(TypedDict, total=False):
    rollout_percent: int
    salt: str
    description: str | None
    updated_by: str


class FeatureFlagService:
    def __init__(self, uow: AbstractUnitOfWork) -> None:
        self._uow = uow

    async def seed_from_config(self, path: Path = settings.TOGGLES_CONFIG_PATH) -> int:
        async_path = AsyncPath(path)
        if not await async_path.exists():
            return 0
        raw = await async_path.read_text(encoding="utf-8")
        flags = json.loads(raw).get("flags", [])
        if not flags:
            return 0
        for flag in flags:
            validate_flag_name(str(flag.get("name", "")))
            pct = flag.get("rollout_percent")
            if pct is not None and not (0 <= int(pct) <= 100):
                raise ValidationDomainError(
                    f"Invalid rollout_percent for flag '{flag.get('name')}': must be 0..100."
                )
            salt = str(flag.get("salt") or "")
            if len(salt) > MAX_SALT_LENGTH:
                raise ValidationDomainError(
                    f"Salt for flag '{flag.get('name')}' exceeds {MAX_SALT_LENGTH} characters."
                )
        async with self._uow as uow:
            await uow.set_tenant_context(None, bypass_rls=True, actor_type="system")
            inserted = await uow.feature_flags.seed_missing(flags)
            await uow.commit()
            return inserted

    async def evaluate_all(
        self,
        *,
        subject_key: str | None = None,
        organization_id: UUID | None = None,
        identity_id: UUID | None = None,
    ) -> dict[str, FlagEvaluation]:
        async with self._uow as uow:
            records = await uow.feature_flags.get_all_records()
            overrides = await uow.feature_flags.get_overrides_for_subject(
                organization_id=organization_id,
                identity_id=identity_id,
            )

        identity_map, org_map = _index_overrides(overrides)
        env_bool = parse_env_overrides()
        env_rollout = parse_rollout_overrides()

        by_name: dict[str, FeatureFlagRecord] = {r.name: r for r in records}
        for name, enabled in env_bool.items():
            by_name[name] = FeatureFlagRecord(
                name=name,
                enabled=enabled,
                rollout_percent=100 if enabled else 0,
                salt=by_name[name].salt if name in by_name else "",
                description=by_name[name].description if name in by_name else None,
            )
        for name, pct in env_rollout.items():
            by_name[name] = FeatureFlagRecord(
                name=name,
                enabled=True,
                rollout_percent=pct,
                salt=by_name[name].salt if name in by_name else "",
                description=by_name[name].description if name in by_name else None,
            )

        results: dict[str, FlagEvaluation] = {}
        for name, rec in sorted(by_name.items()):
            # Env overrides bypass DB targeting overrides for local dev predictability.
            is_env_overridden = name in env_bool or name in env_rollout
            results[name] = evaluate_record(
                rec,
                flag_name=name,
                subject_key=subject_key,
                identity_override=None if is_env_overridden else identity_map.get(name),
                organization_override=None if is_env_overridden else org_map.get(name),
            )
        return results

    async def evaluate(
        self,
        name: str,
        *,
        subject_key: str | None = None,
        organization_id: UUID | None = None,
        identity_id: UUID | None = None,
    ) -> FlagEvaluation:
        rollout_overrides = parse_rollout_overrides()
        bool_overrides = parse_env_overrides()
        if name in rollout_overrides:
            async with self._uow as uow:
                existing = await uow.feature_flags.get_by_name(name)
            record: FeatureFlagRecord | None = FeatureFlagRecord(
                name=name,
                enabled=True,
                rollout_percent=rollout_overrides[name],
                salt=existing.salt if existing is not None else "",
                description=existing.description if existing is not None else None,
            )
            return evaluate_record(record, flag_name=name, subject_key=subject_key)
        if name in bool_overrides:
            enabled = bool_overrides[name]
            record = FeatureFlagRecord(
                name=name, enabled=enabled, rollout_percent=100 if enabled else 0
            )
            return evaluate_record(record, flag_name=name, subject_key=subject_key)

        async with self._uow as uow:
            record = await uow.feature_flags.get_by_name(name)
            overrides = (
                await uow.feature_flags.get_overrides_for_subject(
                    organization_id=organization_id,
                    identity_id=identity_id,
                    flag_name=name,
                )
                if record is not None and record.enabled
                else []
            )
        identity_map, org_map = _index_overrides(overrides)
        return evaluate_record(
            record,
            flag_name=name,
            subject_key=subject_key,
            identity_override=identity_map.get(name),
            organization_override=org_map.get(name),
        )

    async def get_all(
        self,
        *,
        subject_key: str | None = None,
        organization_id: UUID | None = None,
        identity_id: UUID | None = None,
    ) -> dict[str, bool]:
        if (
            subject_key is not None
            or organization_id is not None
            or identity_id is not None
        ):
            evaluated = await self.evaluate_all(
                subject_key=subject_key,
                organization_id=organization_id,
                identity_id=identity_id,
            )
            return {name: ev.enabled for name, ev in evaluated.items()}
        async with self._uow as uow:
            flags = await uow.feature_flags.get_all()
        return {**flags, **parse_env_overrides()}

    async def is_enabled(
        self,
        name: str,
        *,
        subject_key: str | None = None,
        organization_id: UUID | None = None,
        identity_id: UUID | None = None,
    ) -> bool:
        if (
            subject_key is not None
            or organization_id is not None
            or identity_id is not None
        ):
            return (
                await self.evaluate(
                    name,
                    subject_key=subject_key,
                    organization_id=organization_id,
                    identity_id=identity_id,
                )
            ).enabled
        return (await self.get_all()).get(name, False)

    async def set_flag(
        self,
        name: str,
        enabled: bool,
        *,
        rollout_percent: int | None = None,
        salt: str | None = None,
        description: str | None = None,
        changed_by: str | None = None,
    ) -> None:
        clean_name = validate_flag_name(name)
        if rollout_percent is not None and not (0 <= rollout_percent <= 100):
            raise ValidationDomainError("rollout_percent must be between 0 and 100.")
        if salt is not None and len(salt) > MAX_SALT_LENGTH:
            raise ValidationDomainError(
                f"salt must be at most {MAX_SALT_LENGTH} characters."
            )

        actor = changed_by or "cli"
        async with self._uow as uow:
            await uow.set_tenant_context(
                None,
                bypass_rls=True,
                actor_id=actor,
                actor_type="platform",
            )
            repo_kwargs: _SetEnabledKwargs = {
                "description": description,
                "updated_by": actor,
            }
            if rollout_percent is not None:
                repo_kwargs["rollout_percent"] = rollout_percent
            if salt is not None:
                repo_kwargs["salt"] = salt
            await uow.feature_flags.set_enabled(clean_name, enabled, **repo_kwargs)
            await uow.commit()

    async def set_override(
        self,
        flag_name: str,
        *,
        target_type: FlagTargetType,
        target_id: UUID,
        enabled: bool,
        reason: str | None = None,
        changed_by: str | None = None,
    ) -> None:
        clean_name = validate_flag_name(flag_name)
        if target_type not in VALID_TARGET_TYPES:
            raise ValidationDomainError(
                f"Invalid target_type '{target_type}': expected one of {VALID_TARGET_TYPES}."
            )

        actor = changed_by or "cli"
        async with self._uow as uow:
            await uow.set_tenant_context(
                None,
                bypass_rls=True,
                actor_id=actor,
                actor_type="platform",
            )
            if await uow.feature_flags.get_by_name(clean_name) is None:
                raise ResourceNotFoundError(f"Feature flag '{clean_name}' not found.")
            await uow.feature_flags.set_override(
                clean_name,
                target_type=target_type,
                target_id=target_id,
                enabled=enabled,
                reason=reason,
                updated_by=actor,
            )
            await uow.commit()

    async def remove_override(
        self,
        flag_name: str,
        *,
        target_type: FlagTargetType,
        target_id: UUID,
        changed_by: str | None = None,
    ) -> bool:
        clean_name = validate_flag_name(flag_name)
        if target_type not in VALID_TARGET_TYPES:
            raise ValidationDomainError(
                f"Invalid target_type '{target_type}': expected one of {VALID_TARGET_TYPES}."
            )

        actor = changed_by or "cli"
        async with self._uow as uow:
            await uow.set_tenant_context(
                None,
                bypass_rls=True,
                actor_id=actor,
                actor_type="platform",
            )
            deleted = await uow.feature_flags.delete_override(
                clean_name,
                target_type=target_type,
                target_id=target_id,
            )
            await uow.commit()
            return deleted
