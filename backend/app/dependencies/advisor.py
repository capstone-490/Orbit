# 50% or more AI-generated code
"""Links a logged-in (v1) advisor to their v2 organization and membership.

Login still issues a token for an integer t_advisors id, but v2 routes need the
advisor's organization, default subscription and membership. Each v1 advisor gets
an identity with issuer LEGACY_ADVISOR_ISSUER and subject "<advisor id>"; issuer
and subject are what identities are designed to be looked up by (email is never
used as an authorization id). The first time an advisor uses a v2 route, their
identity, organization, default subscription, membership and advisor profile are
created in one transaction.
"""

from typing import Any
from uuid import UUID

from fastapi import Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_advisor
from app.dependencies.uow import get_uow
from app.domain.uow import AbstractUnitOfWork

LEGACY_ADVISOR_ISSUER = "orbit:v1-advisor"
# advisory lock namespace so two first requests can't both provision
PROVISION_LOCK_NAMESPACE = 27

_FIND_MEMBERSHIP = text(
    """
    SELECT m.organization_id, m.id AS membership_id, s.id AS subscription_id
    FROM identities i
    JOIN memberships m ON m.identity_id = i.id AND m.status = 'active'
    JOIN subscriptions s
      ON s.organization_id = m.organization_id
     AND s.is_default = TRUE
     AND s.status = 'active'
    WHERE i.issuer = :issuer AND i.subject = :subject
    ORDER BY m.joined_at
    LIMIT 1
    """
)


async def get_current_membership(
    advisor: dict[str, int] = Depends(get_current_advisor),
    uow: AbstractUnitOfWork = Depends(get_uow),
) -> dict[str, Any]:
    """The logged-in advisor's v2 ids, provisioning them on first use."""
    advisor_id = advisor["id"]
    params = {"issuer": LEGACY_ADVISOR_ISSUER, "subject": str(advisor_id)}

    async with uow:
        # the organization isn't known yet, so the lookup can't be tenant-scoped
        await uow.set_tenant_context(
            None, bypass_rls=True, actor_id=str(advisor_id), actor_type="system"
        )
        session = _session(uow)
        found = (await session.execute(_FIND_MEMBERSHIP, params)).mappings().first()
        if found is None:
            await session.execute(
                text("SELECT pg_advisory_xact_lock(:ns, :id)"),
                {"ns": PROVISION_LOCK_NAMESPACE, "id": advisor_id},
            )
            # another request may have provisioned while we waited for the lock
            found = (await session.execute(_FIND_MEMBERSHIP, params)).mappings().first()
        if found is None:
            ids = await _provision(session, advisor_id)
            await uow.commit()
        else:
            ids = {key: found[key] for key in _ID_KEYS}

    return {"id": advisor_id, **ids}


_ID_KEYS = ("organization_id", "subscription_id", "membership_id")


async def _provision(session: AsyncSession, advisor_id: int) -> dict[str, UUID]:
    username = (
        await session.execute(
            text("SELECT username FROM t_advisors WHERE id = :id"), {"id": advisor_id}
        )
    ).scalar_one_or_none()
    if username is None:
        # a valid token for an advisor who no longer exists
        raise HTTPException(status_code=401, detail="Not authenticated.")

    identity_id = (
        await session.execute(
            text(
                "INSERT INTO identities (issuer, subject, status) "
                "VALUES (:issuer, :subject, 'active') RETURNING id"
            ),
            {"issuer": LEGACY_ADVISOR_ISSUER, "subject": str(advisor_id)},
        )
    ).scalar_one()
    organization_id = (
        await session.execute(
            text(
                "INSERT INTO organizations (name, owner_identity_id, status) "
                "VALUES (:name, :owner, 'active') RETURNING id"
            ),
            {"name": f"{username}'s practice", "owner": identity_id},
        )
    ).scalar_one()
    subscription_id = (
        await session.execute(
            text(
                "INSERT INTO subscriptions "
                "(organization_id, name, purpose, is_default, status) "
                "VALUES (:org, 'Default', 'default', TRUE, 'active') RETURNING id"
            ),
            {"org": organization_id},
        )
    ).scalar_one()
    membership_id = (
        await session.execute(
            text(
                "INSERT INTO memberships (organization_id, identity_id, status) "
                "VALUES (:org, :identity, 'active') RETURNING id"
            ),
            {"org": organization_id, "identity": identity_id},
        )
    ).scalar_one()
    await session.execute(
        text(
            "INSERT INTO advisor_profiles (organization_id, membership_id, display_name) "
            "VALUES (:org, :membership, :name)"
        ),
        {"org": organization_id, "membership": membership_id, "name": username},
    )
    return {
        "organization_id": organization_id,
        "subscription_id": subscription_id,
        "membership_id": membership_id,
    }


def _session(uow: AbstractUnitOfWork) -> AsyncSession:
    session = getattr(uow, "_session", None)
    if session is None:
        raise RuntimeError("UnitOfWork session is not active.")
    return session
