from __future__ import annotations

from typing import Self
from uuid import UUID, uuid7

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.exception_handlers import register_domain_exception_handlers
from app.api.v2.routers.feature_flags import get_feature_flag_service
from app.api.v2.routers.feature_flags import router as ff_router
from app.dependencies.authentication import AuthPrincipal, get_optional_principal
from app.domain.exceptions import ValidationDomainError
from app.domain.repositories import AbstractFeatureFlagRepository
from app.domain.structs import FeatureFlagOverride, FeatureFlagRecord, FlagTargetType
from app.domain.uow import AbstractUnitOfWork
from app.services.feature_flags import FeatureFlagService, compute_bucket


class InMemoryFeatureFlagRepo(AbstractFeatureFlagRepository):
    def __init__(self) -> None:
        self._store: dict[str, FeatureFlagRecord] = {}
        self._overrides: dict[
            tuple[str, FlagTargetType, UUID], FeatureFlagOverride
        ] = {}

    async def get_all(self) -> dict[str, bool]:
        return {k: v.enabled for k, v in sorted(self._store.items())}

    async def get_all_records(self) -> list[FeatureFlagRecord]:
        return [self._store[k] for k in sorted(self._store)]

    async def get_by_name(self, name: str) -> FeatureFlagRecord | None:
        return self._store.get(name)

    async def seed_missing(self, flags: list[dict]) -> int:
        inserted = 0
        for flag in flags:
            name = flag["name"]
            if name in self._store:
                continue
            enabled = bool(flag.get("enabled", False))
            raw_pct = flag.get("rollout_percent")
            pct = int(raw_pct) if raw_pct is not None else (100 if enabled else 0)
            self._store[name] = FeatureFlagRecord(
                name=name,
                enabled=enabled,
                rollout_percent=pct,
                description=flag.get("description"),
            )
            inserted += 1
        return inserted

    async def get_overrides_for_subject(
        self,
        *,
        organization_id: UUID | None = None,
        identity_id: UUID | None = None,
        flag_name: str | None = None,
    ) -> list[FeatureFlagOverride]:
        matches: list[FeatureFlagOverride] = []
        for ov in self._overrides.values():
            if flag_name is not None and ov.flag_name != flag_name:
                continue
            if (
                ov.target_type == "organization" and ov.target_id == organization_id
            ) or (ov.target_type == "identity" and ov.target_id == identity_id):
                matches.append(ov)
        return matches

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
        existing = self._store.get(name)
        pct = (
            rollout_percent
            if rollout_percent is not None
            else (100 if enabled else (existing.rollout_percent if existing else 0))
        )
        self._store[name] = FeatureFlagRecord(
            name=name,
            enabled=enabled,
            rollout_percent=pct,
            salt=salt if salt is not None else (existing.salt if existing else ""),
            description=description
            if description is not None
            else (existing.description if existing else None),
            updated_by=updated_by
            if updated_by is not None
            else (existing.updated_by if existing else None),
        )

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
        self._overrides[(flag_name, target_type, target_id)] = FeatureFlagOverride(
            id=uuid7(),
            flag_name=flag_name,
            target_type=target_type,
            target_id=target_id,
            enabled=enabled,
            reason=reason,
            updated_by=updated_by,
        )

    async def delete_override(
        self,
        flag_name: str,
        *,
        target_type: FlagTargetType,
        target_id: UUID,
    ) -> bool:
        return (
            self._overrides.pop((flag_name, target_type, target_id), None) is not None
        )


class FakeUoW(AbstractUnitOfWork):
    def __init__(self, repo: InMemoryFeatureFlagRepo) -> None:
        self.feature_flags = repo

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *args) -> None:
        return None

    async def set_tenant_context(self, *args, **kwargs) -> None:
        return None

    async def commit(self) -> None:
        return None

    async def rollback(self) -> None:
        return None


@pytest.fixture
def ff_service() -> FeatureFlagService:
    return FeatureFlagService(FakeUoW(InMemoryFeatureFlagRepo()))


@pytest.fixture
def test_principal() -> AuthPrincipal:
    return AuthPrincipal(
        identity_id=uuid7(),
        organization_id=uuid7(),
        subscription_id=uuid7(),
        membership_id=uuid7(),
        email="advisor@orbit.local",
    )


@pytest.fixture
def ab_client(
    ff_service: FeatureFlagService, test_principal: AuthPrincipal
) -> TestClient:
    app = FastAPI()
    register_domain_exception_handlers(app)
    app.include_router(ff_router, prefix="/api/v2")
    app.dependency_overrides[get_feature_flag_service] = lambda: ff_service
    app.dependency_overrides[get_optional_principal] = lambda: test_principal
    return TestClient(app)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("rollout_percent", "expected_variant", "expected_enabled"),
    [
        pytest.param(100, "B", True, id="full-rollout"),
        pytest.param(0, "A", False, id="zero-rollout"),
    ],
)
async def test_ab_flag_returns_expected_variant(
    ab_client: TestClient,
    ff_service: FeatureFlagService,
    rollout_percent: int,
    expected_variant: str,
    expected_enabled: bool,
):
    await ff_service.set_flag(
        "demo-ab",
        True,
        rollout_percent=rollout_percent,
        changed_by="test_user",
    )

    response = ab_client.get("/api/v2/feature-flags/demo-ab")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "private, no-store"
    assert response.json() == {
        "name": "demo-ab",
        "enabled": expected_enabled,
        "variant": expected_variant,
    }


@pytest.mark.asyncio
async def test_ab_response_does_not_expose_user_identity(
    ab_client: TestClient,
    ff_service: FeatureFlagService,
    test_principal: AuthPrincipal,
):
    await ff_service.set_flag(
        "demo-ab", True, rollout_percent=50, changed_by="test_user"
    )

    response = ab_client.get("/api/v2/feature-flags/demo-ab")

    assert response.status_code == 200
    data = response.json()
    assert set(data.keys()) == {"name", "enabled", "variant"}
    assert data["variant"] in {"A", "B"}
    assert str(test_principal.identity_id) not in response.text
    assert test_principal.email not in response.text


@pytest.mark.asyncio
async def test_same_user_receives_consistent_variant(
    ab_client: TestClient,
    ff_service: FeatureFlagService,
):
    await ff_service.set_flag(
        "demo-ab", True, rollout_percent=50, changed_by="test_user"
    )

    first = ab_client.get("/api/v2/feature-flags/demo-ab")
    second = ab_client.get("/api/v2/feature-flags/demo-ab")

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json() == second.json()


@pytest.mark.asyncio
async def test_read_named_feature_flag_and_bulk_list(
    ab_client: TestClient,
    ff_service: FeatureFlagService,
):
    await ff_service.set_flag(
        "new-dashboard",
        True,
        rollout_percent=100,
        changed_by="test_user",
    )

    single = ab_client.get("/api/v2/feature-flags/new-dashboard")
    assert single.status_code == 200
    assert single.json() == {
        "name": "new-dashboard",
        "enabled": True,
        "variant": "B",
    }

    bulk = ab_client.get("/api/v2/feature-flags")
    assert bulk.status_code == 200
    assert bulk.json() == {
        "flags": {"new-dashboard": True},
        "variants": {"new-dashboard": "B"},
    }


@pytest.mark.asyncio
async def test_kill_switch_overrides_rollout_percent_and_preserves_setting(
    ab_client: TestClient,
    ff_service: FeatureFlagService,
):
    await ff_service.set_flag("demo-ab", True, rollout_percent=100, changed_by="ops")
    await ff_service.set_flag("demo-ab", False, changed_by="ops")

    off_res = ab_client.get("/api/v2/feature-flags/demo-ab")
    assert off_res.json() == {"name": "demo-ab", "enabled": False, "variant": "A"}


@pytest.mark.asyncio
async def test_anonymous_visitor_gets_sticky_bucket_cookie(
    ff_service: FeatureFlagService,
):
    await ff_service.set_flag("demo-ab", True, rollout_percent=50, changed_by="ops")

    app = FastAPI()
    app.include_router(ff_router, prefix="/api/v2")
    app.dependency_overrides[get_feature_flag_service] = lambda: ff_service
    app.dependency_overrides[get_optional_principal] = lambda: None

    with TestClient(app) as anon_client:
        first = anon_client.get("/api/v2/feature-flags/demo-ab")
        assert first.status_code == 200
        assert "orbit_ab_bucket" in anon_client.cookies

        second = anon_client.get("/api/v2/feature-flags/demo-ab")
        assert second.json() == first.json()


@pytest.mark.asyncio
@pytest.mark.parametrize("bad_pct", [-1, 101])
async def test_set_flag_rejects_out_of_range_rollout(
    ff_service: FeatureFlagService, bad_pct: int
):
    with pytest.raises(ValidationDomainError):
        await ff_service.set_flag("demo-ab", True, rollout_percent=bad_pct)


def test_salted_bucketing_is_balanced_and_orthogonal():
    subjects = [f"identity:{i}" for i in range(1000)]
    exp1_b = sum(compute_bucket("exp-1", s) < 50 for s in subjects)
    same_bucket = sum(
        (compute_bucket("exp-1", s) < 50) == (compute_bucket("exp-2", s) < 50)
        for s in subjects
    )
    # Expect ~500 in treatment and ~500 matching across independent experiments
    assert 440 <= exp1_b <= 560
    assert 440 <= same_bucket <= 560


@pytest.mark.asyncio
async def test_org_override_and_identity_precedence(
    ab_client: TestClient,
    ff_service: FeatureFlagService,
    test_principal: AuthPrincipal,
):
    # Global flag active at 0% rollout
    await ff_service.set_flag(
        "use_v2_workspace", True, rollout_percent=0, changed_by="ops"
    )
    assert (
        ab_client.get("/api/v2/feature-flags/use_v2_workspace").json()["enabled"]
        is False
    )

    # Organization opt-in enables it for the tenant
    await ff_service.set_override(
        "use_v2_workspace",
        target_type="organization",
        target_id=test_principal.organization_id,
        enabled=True,
        reason="Beta org",
        changed_by="ops",
    )
    assert ab_client.get("/api/v2/feature-flags/use_v2_workspace").json() == {
        "name": "use_v2_workspace",
        "enabled": True,
        "variant": "B",
    }

    # Identity opt-out overrides the organization opt-in
    await ff_service.set_override(
        "use_v2_workspace",
        target_type="identity",
        target_id=test_principal.identity_id,
        enabled=False,
        reason="QA control user",
        changed_by="ops",
    )
    assert ab_client.get("/api/v2/feature-flags/use_v2_workspace").json() == {
        "name": "use_v2_workspace",
        "enabled": False,
        "variant": "A",
    }

    # Removing the identity override falls back to the org override
    removed = await ff_service.remove_override(
        "use_v2_workspace",
        target_type="identity",
        target_id=test_principal.identity_id,
        changed_by="ops",
    )
    assert removed is True
    assert (
        ab_client.get("/api/v2/feature-flags/use_v2_workspace").json()["enabled"]
        is True
    )

    # Global kill switch beats org override
    await ff_service.set_flag("use_v2_workspace", False, changed_by="ops")
    assert (
        ab_client.get("/api/v2/feature-flags/use_v2_workspace").json()["enabled"]
        is False
    )


def test_salt_rotation_rerandomizes_cohorts():
    subjects = [f"identity:{i}" for i in range(500)]
    before = [compute_bucket("demo-ab", s, salt="") < 50 for s in subjects]
    after = [compute_bucket("demo-ab", s, salt="v2") < 50 for s in subjects]
    changed = sum(a != b for a, b in zip(before, after, strict=True))
    # Roughly half of subjects should flip when re-salted
    assert 200 <= changed <= 300


@pytest.mark.asyncio
@pytest.mark.parametrize("bad_name", ["", "Uppercase", "has space", "-leading-dash"])
async def test_set_flag_rejects_invalid_names(
    ff_service: FeatureFlagService, bad_name: str
):
    with pytest.raises(ValidationDomainError):
        await ff_service.set_flag(bad_name, True)
