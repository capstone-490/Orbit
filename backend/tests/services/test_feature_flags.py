from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.feature_flags import FeatureFlagService, parse_env_overrides


@pytest.fixture
def uow():
    mock = MagicMock()
    mock.__aenter__ = AsyncMock(return_value=mock)
    mock.__aexit__ = AsyncMock(return_value=None)
    mock.set_tenant_context = AsyncMock()
    mock.commit = AsyncMock()
    mock.feature_flags.seed_missing = AsyncMock(return_value=2)
    mock.feature_flags.get_all = AsyncMock(
        return_value={"feature_a": True, "feature_b": False}
    )
    mock.feature_flags.set_enabled = AsyncMock()
    return mock


@pytest.fixture
def service(uow):
    return FeatureFlagService(uow)


# ------------------------------------------------------------------
# parse_env_overrides
# ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (
            "feature_a=true,feature_b=false,feature_c=yes,feature_d=1",
            {
                "feature_a": True,
                "feature_b": False,
                "feature_c": True,
                "feature_d": True,
            },
        ),
        (
            "feature_a=true,invalid,feature_b=no,=true",
            {"feature_a": True, "feature_b": False},
        ),
        ("", {}),
    ],
)
def test_parse_env_overrides(raw, expected):
    assert parse_env_overrides(raw) == expected


def test_parse_env_overrides_from_environment(monkeypatch):
    monkeypatch.setenv("FEATURE_FLAG_OVERRIDES", "feature_a=true,feature_b=off")

    assert parse_env_overrides() == {"feature_a": True, "feature_b": False}


# ------------------------------------------------------------------
# seed_from_config
# ------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("create_empty_file", [False, True])
async def test_seed_from_config_noop_when_missing_or_empty(
    service,
    uow,
    tmp_path,
    create_empty_file,
):
    config = tmp_path / "flags.json"
    if create_empty_file:
        config.write_text(json.dumps({"flags": []}))

    assert await service.seed_from_config(config) == 0
    uow.feature_flags.seed_missing.assert_not_awaited()
    uow.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_seed_from_config(service, uow, tmp_path):
    flags = [
        {"name": "feature_a", "enabled": True},
        {"name": "feature_b", "enabled": False},
    ]
    config = tmp_path / "flags.json"
    config.write_text(json.dumps({"flags": flags}))

    result = await service.seed_from_config(config)

    assert result == 2
    uow.set_tenant_context.assert_awaited_once_with(
        None,
        bypass_rls=True,
        actor_type="system",
    )
    uow.feature_flags.seed_missing.assert_awaited_once_with(flags)
    uow.commit.assert_awaited_once()


# ------------------------------------------------------------------
# get_all & is_enabled
# ------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        (
            {"feature_c": True},
            {"feature_a": True, "feature_b": False, "feature_c": True},
        ),
        (
            {"feature_a": False},
            {"feature_a": False, "feature_b": False},
        ),
    ],
)
async def test_get_all_merges_and_overrides(service, overrides, expected):
    with patch(
        "app.services.feature_flags.parse_env_overrides",
        return_value=overrides,
    ):
        assert await service.get_all() == expected


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("flag_name", "expected"),
    [
        ("feature_a", True),
        ("feature_b", False),
        ("unknown", False),
    ],
)
async def test_is_enabled(service, flag_name, expected):
    assert await service.is_enabled(flag_name) is expected


# ------------------------------------------------------------------
# set_flag
# ------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("kwargs", "expected_actor", "expected_description"),
    [
        (
            {"description": "Test feature", "changed_by": "admin"},
            "admin",
            "Test feature",
        ),
        (
            {},
            "cli",
            None,
        ),
    ],
)
async def test_set_flag(
    service,
    uow,
    kwargs,
    expected_actor,
    expected_description,
):
    await service.set_flag("feature_a", True, **kwargs)

    uow.set_tenant_context.assert_awaited_once_with(
        None,
        bypass_rls=True,
        actor_id=expected_actor,
        actor_type="platform",
    )
    uow.feature_flags.set_enabled.assert_awaited_once_with(
        "feature_a",
        True,
        description=expected_description,
        updated_by=expected_actor,
    )
    uow.commit.assert_awaited_once()
