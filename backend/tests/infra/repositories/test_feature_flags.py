from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.dialects import postgresql

from app.infrastructure.repositories.feature_flag import SqlAlchemyFeatureFlagRepository


def _compile_pg(stmt) -> tuple[str, dict[str, object]]:
    compiled = stmt.compile(dialect=postgresql.dialect())
    return str(compiled), dict(compiled.params)


def _scalar_result(first_value):
    result = MagicMock()
    result.first.return_value = first_value
    return result


@pytest.fixture
def session():
    mock = MagicMock()
    mock.execute = AsyncMock()
    return mock


@pytest.fixture
def repo(session):
    return SqlAlchemyFeatureFlagRepository(session)


# ------------------------------------------------------------------
# get_all
# ------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_all_returns_sorted_flag_mapping(repo, session):
    rows_result = MagicMock()
    rows_result.all.return_value = [("alpha", 1), ("beta", 0)]
    session.execute.return_value = rows_result

    flags = await repo.get_all()

    assert flags == {"alpha": True, "beta": False}
    stmt = session.execute.await_args.args[0]
    sql, _ = _compile_pg(stmt)
    assert "ORDER BY" in sql
    assert "name ASC" in sql


@pytest.mark.asyncio
async def test_get_all_empty(repo, session):
    rows_result = MagicMock()
    rows_result.all.return_value = []
    session.execute.return_value = rows_result

    assert await repo.get_all() == {}


# ------------------------------------------------------------------
# seed_missing
# ------------------------------------------------------------------


@pytest.mark.asyncio
async def test_seed_missing_empty_list_skips_db(repo, session):
    assert await repo.seed_missing([]) == 0
    session.execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_seed_missing_counts_only_inserted_rows_and_sets_defaults(
    repo,
    session,
):
    session.execute.side_effect = [
        _scalar_result(("flag_a",)),  # inserted
        _scalar_result(None),  # conflict -> ignored
    ]

    inserted = await repo.seed_missing(
        [
            {"name": "flag_a", "enabled": True, "description": "Enabled flag"},
            {"name": "flag_b"},  # defaults: enabled=False, description=None
        ]
    )

    assert inserted == 1
    assert session.execute.await_count == 2

    sql_a, params_a = _compile_pg(session.execute.await_args_list[0].args[0])
    assert "ON CONFLICT (name) DO NOTHING" in sql_a
    assert "RETURNING" in sql_a
    assert params_a["name"] == "flag_a"
    assert params_a["enabled"] is True
    assert params_a["rollout_percent"] == 100
    assert params_a["description"] == "Enabled flag"

    _, params_b = _compile_pg(session.execute.await_args_list[1].args[0])
    assert params_b["name"] == "flag_b"
    assert params_b["enabled"] is False
    assert params_b["rollout_percent"] == 0
    assert params_b["description"] is None


# ------------------------------------------------------------------
# set_enabled
# ------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("enabled", "expected_rollout"),
    [(True, 100), (False, 0)],
)
async def test_set_enabled_upserts_with_description(
    repo,
    session,
    enabled,
    expected_rollout,
):
    await repo.set_enabled("feature_x", enabled, description="Updated desc")

    session.execute.assert_awaited_once()
    sql, params = _compile_pg(session.execute.await_args.args[0])
    insert_part, update_part = sql.split("ON CONFLICT (name) DO UPDATE SET")

    assert "description" in insert_part
    assert "description" in update_part
    assert params["name"] == "feature_x"
    assert params["enabled"] is enabled
    assert params["rollout_percent"] == expected_rollout
    assert params["description"] == "Updated desc"


@pytest.mark.asyncio
async def test_set_enabled_without_description_preserves_existing_on_conflict(
    repo,
    session,
):
    await repo.set_enabled("feature_x", True, description=None)

    session.execute.assert_awaited_once()
    sql, params = _compile_pg(session.execute.await_args.args[0])
    insert_part, update_part = sql.split("ON CONFLICT (name) DO UPDATE SET")

    assert "description" in insert_part
    assert "description" not in update_part
    assert params["description"] is None
