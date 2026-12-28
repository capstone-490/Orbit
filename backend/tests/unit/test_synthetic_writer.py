# Substantial AI assistance used;
from unittest.mock import AsyncMock, Mock

import pytest

from scripts.synthetic import writer
from scripts.synthetic.generator import TABLE_ORDER, generate

# build_insert_statement


def test_build_insert_statement_uses_row_keys_as_columns():
    rows = [{"id": 1, "name": "a"}, {"id": 2, "name": "b"}]

    statement = writer.build_insert_statement("organizations", rows)

    assert statement == ("INSERT INTO organizations (id, name) VALUES (:id, :name)")


@pytest.mark.parametrize(
    ("table", "rows", "message"),
    [
        ("not_a_table", [{"id": 1}], "Unknown synthetic table"),
        ("clients", [], "No rows"),
        ("clients", [{"id": 1}, {"id": 2, "extra": 3}], "inconsistent columns"),
    ],
)
def test_build_insert_statement_rejects_bad_input(table, rows, message):
    with pytest.raises(ValueError, match=message):
        writer.build_insert_statement(table, rows)


def test_build_insert_statement_accepts_rows_with_reordered_keys():
    rows = [{"id": 1, "name": "a"}, {"name": "b", "id": 2}]

    statement = writer.build_insert_statement("organizations", rows)

    assert statement == "INSERT INTO organizations (id, name) VALUES (:id, :name)"


# validate_seeding_environment


@pytest.mark.parametrize("environment", ["local", "dev", "test"])
def test_seeding_allowed_in_non_production_environments(environment):
    writer.validate_seeding_environment(environment)


def test_staging_requires_explicit_opt_in():
    with pytest.raises(writer.SeedingNotAllowedError, match="--allow-staging"):
        writer.validate_seeding_environment("staging")

    writer.validate_seeding_environment("staging", allow_staging=True)


@pytest.mark.parametrize("environment", ["production", "prod", "", "Production"])
def test_seeding_refused_outside_allowlist(environment):
    with pytest.raises(writer.SeedingNotAllowedError):
        writer.validate_seeding_environment(environment, allow_staging=True)


# insert_synthetic_rows (fake session, no database)


def executed_tables(session: AsyncMock) -> list[str]:
    """Table names from the INSERT statements the fake session received."""
    return [
        str(call.args[0]).split()[2]  # "INSERT INTO <table> (...)"
        for call in session.execute.call_args_list
    ]


async def test_inserts_tables_in_foreign_key_order():
    session = AsyncMock()
    data = generate(42)

    counts = await writer.insert_synthetic_rows(session, data)

    assert executed_tables(session) == list(TABLE_ORDER)
    assert counts == {table: len(data[table]) for table in TABLE_ORDER}


async def test_each_table_is_one_executemany_with_all_rows():
    session = AsyncMock()
    data = generate(42)

    await writer.insert_synthetic_rows(session, data)

    for call, table in zip(session.execute.call_args_list, TABLE_ORDER, strict=True):
        assert call.args[1] == data[table]


async def test_empty_table_is_skipped_and_counted_as_zero():
    session = AsyncMock()
    data = generate(42)
    data["clients"] = []

    counts = await writer.insert_synthetic_rows(session, data)

    assert counts["clients"] == 0
    assert "clients" not in executed_tables(session)


async def test_unknown_table_rejected_before_any_insert():
    session = AsyncMock()
    data = {**generate(42), "not_a_table": [{"id": 1}]}

    with pytest.raises(ValueError, match="Unknown synthetic tables"):
        await writer.insert_synthetic_rows(session, data)

    session.execute.assert_not_called()


async def test_invalid_data_fails_before_any_insert():
    session = AsyncMock()
    data = generate(42)
    data["clients"][1] = {"id": 1}  # inconsistent columns; later tables follow it

    with pytest.raises(ValueError, match="inconsistent columns"):
        await writer.insert_synthetic_rows(session, data)

    session.execute.assert_not_called()


# seed_synthetic_database guard


async def test_production_refused_before_connecting(monkeypatch):
    monkeypatch.setattr(writer.settings, "ENVIRONMENT", "production")
    # build_async_engine is synchronous, so use Mock (not AsyncMock):
    # the side effect fires on the call itself.
    build_engine = Mock(side_effect=AssertionError("must not connect"))
    monkeypatch.setattr(writer, "build_async_engine", build_engine)

    with pytest.raises(writer.SeedingNotAllowedError):
        await writer.seed_synthetic_database(seed=42)

    build_engine.assert_not_called()
