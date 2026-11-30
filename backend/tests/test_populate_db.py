from unittest.mock import MagicMock

import pytest
from sqlalchemy.exc import SQLAlchemyError

import populate_db


@pytest.fixture
def database(monkeypatch):
    engine = MagicMock()
    connection = engine.begin.return_value.__enter__.return_value
    connection.execute.return_value.scalar.side_effect = range(1, 10)
    monkeypatch.setattr(populate_db, "create_engine", lambda *args, **kwargs: engine)
    return engine, connection


def test_populate_database_inserts_demo_data(database, capsys):
    engine, connection = database

    populate_db.populate_database()

    statements = [str(call.args[0]) for call in connection.execute.call_args_list]
    assert len(statements) == 13
    assert sum("INSERT INTO clients " in statement for statement in statements) == 4
    for table in ("client_income", "client_expenses", "client_assets", "client_debts"):
        assert any(f"INSERT INTO {table} " in statement for statement in statements)
    rls_connection = engine.connect.return_value.__enter__.return_value
    rls_connection.commit.assert_called_once()
    assert "Database population complete!" in capsys.readouterr().out


def test_populate_database_reports_rls_failure_and_continues(database, capsys):
    engine, connection = database
    engine.connect.return_value.__enter__.side_effect = SQLAlchemyError("RLS denied")

    populate_db.populate_database()

    assert "Warning: could not disable row-level security" in capsys.readouterr().out
    assert connection.execute.call_count == 13


def test_populate_database_propagates_insert_errors(database, capsys):
    _, connection = database
    connection.execute.side_effect = SQLAlchemyError("insert failed")

    with pytest.raises(SQLAlchemyError, match="insert failed"):
        populate_db.populate_database()

    assert "insert failed" in capsys.readouterr().out
