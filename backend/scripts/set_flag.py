from __future__ import annotations

import argparse
import asyncio
from uuid import UUID

from app.core.config import settings
from app.domain.structs import FlagTargetType
from app.infrastructure.database import build_async_engine, build_session_factory
from app.infrastructure.uow import SqlAlchemyUnitOfWork
from app.services.feature_flags import FeatureFlagService


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Configure a feature flag or org/identity override."
    )
    parser.add_argument("flag_name", help="Feature flag name")
    parser.add_argument("enabled", choices=["true", "false"], help="Target state")
    parser.add_argument(
        "--rollout-percent",
        type=int,
        default=None,
        help="Optional rollout percentage (0-100) for global flag updates.",
    )
    parser.add_argument(
        "--salt",
        default=None,
        help="Optional bucketing salt (max 64 chars) to re-randomize A/B cohorts.",
    )
    parser.add_argument("--description", default=None)
    parser.add_argument("--changed-by", default="dev")

    target_group = parser.add_mutually_exclusive_group()
    target_group.add_argument(
        "--org-id", type=UUID, default=None, help="Target organization UUID"
    )
    target_group.add_argument(
        "--identity-id", type=UUID, default=None, help="Target identity UUID"
    )
    parser.add_argument(
        "--reason", default=None, help="Audit reason for target override"
    )
    parser.add_argument(
        "--clear-override",
        action="store_true",
        help="Remove the specified --org-id or --identity-id override.",
    )
    return parser.parse_args(argv)


async def _run(args: argparse.Namespace) -> None:
    enabled = args.enabled == "true"
    org_id: UUID | None = getattr(args, "org_id", None)
    identity_id: UUID | None = getattr(args, "identity_id", None)
    clear_override: bool = getattr(args, "clear_override", False)

    engine = build_async_engine(settings.sqlalchemy_database_uri)
    try:
        session_factory = build_session_factory(engine)
        service = FeatureFlagService(SqlAlchemyUnitOfWork(session_factory))

        if org_id is not None or identity_id is not None:
            target_type: FlagTargetType = (
                "organization" if org_id is not None else "identity"
            )
            target_id = org_id if org_id is not None else identity_id
            assert target_id is not None
            if clear_override:
                await service.remove_override(
                    args.flag_name,
                    target_type=target_type,
                    target_id=target_id,
                    changed_by=args.changed_by,
                )
            else:
                await service.set_override(
                    args.flag_name,
                    target_type=target_type,
                    target_id=target_id,
                    enabled=enabled,
                    reason=getattr(args, "reason", None),
                    changed_by=args.changed_by,
                )
            return

        rollout_percent: int | None = getattr(args, "rollout_percent", None)
        salt: str | None = getattr(args, "salt", None)
        if salt is not None:
            await service.set_flag(
                args.flag_name,
                enabled,
                rollout_percent=rollout_percent,
                salt=salt,
                description=args.description,
                changed_by=args.changed_by,
            )
        else:
            await service.set_flag(
                args.flag_name,
                enabled,
                rollout_percent=rollout_percent,
                description=args.description,
                changed_by=args.changed_by,
            )
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> None:
    args = _parse_args(argv)
    asyncio.run(_run(args))


if __name__ == "__main__":
    main()
