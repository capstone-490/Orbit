from __future__ import annotations

import argparse
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid7

import pytest

from scripts import set_flag


@pytest.fixture
def engine():
    mock = MagicMock()
    mock.dispose = AsyncMock()
    return mock


@pytest.fixture
def service():
    mock = MagicMock()
    mock.set_flag = AsyncMock()
    mock.set_override = AsyncMock()
    mock.remove_override = AsyncMock()
    return mock


@pytest.fixture
def mocked_dependencies(engine, service):
    with (
        patch(
            "scripts.set_flag.build_async_engine",
            return_value=engine,
        ) as build_engine,
        patch("scripts.set_flag.build_session_factory") as build_session_factory,
        patch("scripts.set_flag.SqlAlchemyUnitOfWork") as uow,
        patch(
            "scripts.set_flag.FeatureFlagService",
            return_value=service,
        ) as feature_flag_service,
    ):
        yield {
            "build_engine": build_engine,
            "build_session_factory": build_session_factory,
            "uow": uow,
            "feature_flag_service": feature_flag_service,
        }


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("enabled", "expected", "rollout_percent"),
    [
        ("true", True, None),
        ("false", False, None),
        ("true", True, 50),
        ("true", True, 100),
        ("false", False, 0),
    ],
)
async def test_run_sets_flag(
    engine,
    service,
    mocked_dependencies,
    enabled,
    expected,
    rollout_percent,
):
    args = argparse.Namespace(
        flag_name="new_feature",
        enabled=enabled,
        rollout_percent=rollout_percent,
        description="Feature description",
        changed_by="admin",
    )
    await set_flag._run(args)
    mocked_dependencies["build_engine"].assert_called_once_with(
        set_flag.settings.sqlalchemy_database_uri
    )
    mocked_dependencies["build_session_factory"].assert_called_once_with(engine)
    mocked_dependencies["uow"].assert_called_once()
    service.set_flag.assert_awaited_once_with(
        "new_feature",
        expected,
        rollout_percent=rollout_percent,
        description="Feature description",
        changed_by="admin",
    )
    engine.dispose.assert_awaited_once()


@pytest.mark.asyncio
async def test_run_sets_flag_with_salt(engine, service, mocked_dependencies):
    args = argparse.Namespace(
        flag_name="demo-ab",
        enabled="true",
        rollout_percent=50,
        salt="cohort-v2",
        description=None,
        changed_by="ops",
    )
    await set_flag._run(args)
    service.set_flag.assert_awaited_once_with(
        "demo-ab",
        True,
        rollout_percent=50,
        salt="cohort-v2",
        description=None,
        changed_by="ops",
    )
    engine.dispose.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("target_type", ["organization", "identity"])
async def test_run_sets_and_clears_target_override(
    engine,
    service,
    mocked_dependencies,
    target_type,
):
    target_id = uuid7()
    args = argparse.Namespace(
        flag_name="use_v2_workspace",
        enabled="true",
        org_id=target_id if target_type == "organization" else None,
        identity_id=target_id if target_type == "identity" else None,
        reason="Beta rollout",
        clear_override=False,
        description=None,
        changed_by="ops",
    )
    await set_flag._run(args)
    service.set_override.assert_awaited_once_with(
        "use_v2_workspace",
        target_type=target_type,
        target_id=target_id,
        enabled=True,
        reason="Beta rollout",
        changed_by="ops",
    )
    service.set_flag.assert_not_awaited()

    args.clear_override = True
    await set_flag._run(args)
    service.remove_override.assert_awaited_once_with(
        "use_v2_workspace",
        target_type=target_type,
        target_id=target_id,
        changed_by="ops",
    )
    assert engine.dispose.await_count == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("failing_target", ["service_init", "service_call"])
async def test_run_always_disposes_engine_on_error(
    engine,
    service,
    mocked_dependencies,
    failing_target,
):
    if failing_target == "service_init":
        mocked_dependencies["feature_flag_service"].side_effect = RuntimeError("boom")
    else:
        service.set_flag.side_effect = RuntimeError("boom")
    args = argparse.Namespace(
        flag_name="new_feature",
        enabled="true",
        description=None,
        changed_by="dev",
    )
    with pytest.raises(RuntimeError, match="boom"):
        await set_flag._run(args)
    engine.dispose.assert_awaited_once()


@pytest.mark.parametrize(
    ("argv", "expected_description", "expected_changed_by", "expected_rollout"),
    [
        (
            [
                "new_feature",
                "true",
                "--rollout-percent",
                "50",
                "--description",
                "Feature description",
                "--changed-by",
                "admin",
            ],
            "Feature description",
            "admin",
            50,
        ),
        (
            ["new_feature", "false"],
            None,
            "dev",
            None,
        ),
    ],
)
def test_main_parses_arguments(
    argv,
    expected_description,
    expected_changed_by,
    expected_rollout,
):
    with patch("scripts.set_flag._run", new_callable=AsyncMock) as run_mock:
        set_flag.main(argv)
    run_mock.assert_awaited_once()
    args = run_mock.await_args.args[0]
    assert args.flag_name == "new_feature"
    assert args.enabled == argv[1]
    assert args.rollout_percent == expected_rollout
    assert args.description == expected_description
    assert args.changed_by == expected_changed_by


@pytest.mark.parametrize("argv", [[], ["new_feature"], ["new_feature", "invalid"]])
def test_main_rejects_invalid_arguments(argv):
    with (
        patch("scripts.set_flag._run", new_callable=AsyncMock) as run_mock,
        pytest.raises(SystemExit) as exc_info,
    ):
        set_flag.main(argv)
    assert exc_info.value.code == 2
    run_mock.assert_not_awaited()
