# Substantial AI assistance used;
"""Write generated synthetic data to the database.

The database writer has two layers:

- insert_synthetic_rows(): Inserts rows using the caller's active transaction.
  It never starts, commits, or rolls back a transaction. This allows tests
  and other seed operations to insert data within the same transaction.

- write_synthetic_data(): Manages the complete seeding transaction. It
  configures the database session, checks whether synthetic data already
  exists, inserts all generated rows, and commits everything together.

seed_synthetic_database() is the main entry point. It uses the application's
database configuration and verifies that the current environment allows
seeding before establishing a database connection.

The lower-level functions accept a session or session factory directly,
allowing them to work with test databases without checking the environment.

All generated data must be inserted in a single transaction because
organizations and their default subscriptions must be committed together.
A deferred database trigger verifies at COMMIT that every active organization
has a default subscription. If any operation fails, the entire transaction
is rolled back.

The writer connects using the application's unprivileged database role
(DB_USER). Since tenant tables enforce FORCE ROW LEVEL SECURITY, the
transaction enables app.bypass_rls, which is recognized by the
tenant_isolation_fence policy.

The audit trigger runs as SECURITY DEFINER and continues recording every
insert in audit_events.
"""

import logging
from collections.abc import Mapping, Sequence
from typing import Any

from sqlalchemy import TextClause, bindparam, text
from sqlalchemy.dialects.postgresql import TSTZRANGE
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import settings
from app.infrastructure.database import build_async_engine, build_session_factory
from scripts.synthetic.generator import ISSUER, TABLE_ORDER, Row, generate

logger = logging.getLogger(__name__)


# Environments that may be seeded without any extra flag.
SEEDABLE_ENVIRONMENTS = frozenset({"local", "dev", "test"})

# Shared, production-like environments: seeded only when the caller opts in
# explicitly (seed_db --allow-staging), so a misconfigured run cannot do it.
OPT_IN_ENVIRONMENTS = frozenset({"staging"})

# Identifies synthetic seeding activity in the audit log.
AUDIT_ACTOR_TYPE = "system"
AUDIT_ACTOR_ID = "synthetic-seed"

# Key for the transaction-level advisory lock that serializes concurrent
# seeders. Any constant bigint works; it only needs to be unique among
# advisory locks used by this application.
SEED_ADVISORY_LOCK_KEY = 0x0B17_5EED


# PostgreSQL column types that must be explicitly declared when binding
# parameters because asyncpg cannot infer them from an untyped text clause.
COLUMN_TYPES = {
    "scheduled_range": TSTZRANGE,
}


class SeedingNotAllowedError(RuntimeError):
    """Raised when the current environment does not permit synthetic seeding."""


class SyntheticDataAlreadyPresentError(RuntimeError):
    """Raised when synthetic seed data already exists in the database."""


class SyntheticSeedFailedError(RuntimeError):
    """Raised when the database rejects the synthetic seed transaction.

    Wraps errors raised during inserts or at COMMIT (for example, the
    deferred default-subscription trigger). The transaction is rolled back.
    """


def validate_seeding_environment(
    environment: str,
    *,
    allow_staging: bool = False,
) -> None:
    """Ensure synthetic data seeding is allowed in the current environment."""
    if environment in SEEDABLE_ENVIRONMENTS:
        return

    if environment in OPT_IN_ENVIRONMENTS:
        if allow_staging:
            return
        raise SeedingNotAllowedError(
            f"Seeding {environment!r} requires an explicit opt-in "
            "(seed_db --synthetic --allow-staging)."
        )

    raise SeedingNotAllowedError(
        f"Cannot seed synthetic data in environment {environment!r}. "
        f"Allowed environments: {sorted(SEEDABLE_ENVIRONMENTS)}, "
        f"or {sorted(OPT_IN_ENVIRONMENTS)} with --allow-staging"
    )


def build_insert_statement(table_name: str, rows: Sequence[Row]) -> str:
    """Build a parameterized INSERT statement using the generated row columns.

    Table and column names originate from the trusted synthetic data generator.
    All row values are passed separately as bound parameters.
    """
    if table_name not in TABLE_ORDER:
        raise ValueError(f"Unknown synthetic table: {table_name!r}")

    if not rows:
        raise ValueError(f"No rows provided for table {table_name!r}")

    column_names = list(rows[0])
    expected_columns = set(column_names)

    # Every row inserted into the same table must have the same columns.
    # Key order does not matter: values are bound by name.
    for row in rows[1:]:
        if set(row) != expected_columns:
            raise ValueError(
                f"Rows for {table_name!r} have inconsistent columns: "
                f"expected {sorted(expected_columns)}, got {sorted(row)}"
            )
    columns_sql = ", ".join(column_names)
    parameters_sql = ", ".join(f":{column}" for column in column_names)

    return f"INSERT INTO {table_name} ({columns_sql}) VALUES ({parameters_sql})"


def build_insert_clause(
    table_name: str,
    rows: Sequence[Row],
) -> TextClause:
    """Create an SQLAlchemy INSERT clause with explicitly typed parameters."""
    statement = text(build_insert_statement(table_name, rows))

    typed_parameters = [
        bindparam(column_name, type_=COLUMN_TYPES[column_name])
        for column_name in rows[0]
        if column_name in COLUMN_TYPES
    ]

    if typed_parameters:
        statement = statement.bindparams(*typed_parameters)

    return statement


async def configure_transaction_context(session: AsyncSession) -> None:
    """Configure RLS bypass and audit identity for the current transaction.

    Transaction-local settings are used so these values automatically reset
    when the transaction ends.

    This follows the same approach as SqlAlchemyUnitOfWork.set_tenant_context().
    """
    await session.execute(
        text(
            """
            SELECT
                set_config('app.current_org_id', '', true),
                set_config('app.bypass_rls', 'on', true),
                set_config('app.actor_type', :actor_type, true),
                set_config('app.actor_id', :actor_id, true)
            """
        ),
        {
            "actor_type": AUDIT_ACTOR_TYPE,
            "actor_id": AUDIT_ACTOR_ID,
        },
    )


async def acquire_seed_lock(session: AsyncSession) -> None:
    """Serialize concurrent seeders for the rest of the transaction.

    A second seeder blocks here until the first commits or rolls back. It
    then sees the committed rows in has_existing_synthetic_data() and gets
    the clean "already present" error instead of a unique violation.
    The lock is released automatically when the transaction ends.
    """
    await session.execute(
        text("SELECT pg_advisory_xact_lock(:key)"),
        {"key": SEED_ADVISORY_LOCK_KEY},
    )


async def has_existing_synthetic_data(session: AsyncSession) -> bool:
    """Check whether synthetic data has already been inserted.

    The identities table is global and does not use RLS, so this check
    can detect previously seeded data regardless of the current tenant.
    """
    result = await session.execute(
        text(
            """
            SELECT EXISTS (
                SELECT 1
                FROM identities
                WHERE issuer = :issuer
            )
            """
        ),
        {"issuer": ISSUER},
    )

    return bool(result.scalar_one())


async def insert_synthetic_rows(
    session: AsyncSession,
    generated_data: Mapping[str, Sequence[Row]],
) -> dict[str, int]:
    """Insert generated rows in dependency order using the caller's transaction.

    This function does not begin, commit, or roll back transactions.

    The caller is responsible for:
    - Executing this function inside an active transaction.
    - Configuring the transaction context with
      configure_transaction_context() before inserting rows.

    All INSERT statements are validated before the first database write.

    Returns:
        A dictionary containing the number of inserted rows for each table.

    Raises:
        ValueError: If an unknown table or inconsistent row structure is found.
    """
    unknown_tables = set(generated_data) - set(TABLE_ORDER)

    if unknown_tables:
        raise ValueError(f"Unknown synthetic tables: {sorted(unknown_tables)}")

    # Prepare and validate every INSERT statement before writing anything.
    insert_statements = {
        table_name: build_insert_clause(table_name, generated_data[table_name])
        for table_name in TABLE_ORDER
        if generated_data.get(table_name)
    }

    inserted_counts: dict[str, int] = {}

    # Insert tables in the order required by their foreign-key dependencies.
    for table_name in TABLE_ORDER:
        table_rows = generated_data.get(table_name, ())

        if not table_rows:
            inserted_counts[table_name] = 0
            continue

        # Passing multiple parameter dictionaries executes a batch INSERT.
        await session.execute(
            insert_statements[table_name],
            list(table_rows),
        )

        inserted_counts[table_name] = len(table_rows)

        # Not "inserted": nothing is saved until the caller commits, and
        # deferred checks at COMMIT can still roll everything back.
        logger.debug(
            "Staged %d synthetic rows for %s",
            len(table_rows),
            table_name,
        )

    return inserted_counts


async def write_synthetic_data(
    session_factory: async_sessionmaker[AsyncSession],
    generated_data: Mapping[str, Sequence[Row]],
) -> dict[str, int]:
    """Insert all synthetic data and commit it in one transaction.

    This function owns the transaction lifecycle:
    1. Opens a database session and begins a transaction.
    2. Configures RLS bypass and the audit actor.
    3. Takes an advisory lock so concurrent seeders run one at a time.
    4. Checks whether synthetic data already exists.
    5. Inserts all generated rows.
    6. Commits the transaction.

    If any operation fails, the transaction is automatically rolled back.

    Environment validation is intentionally handled by
    seed_synthetic_database(), not by this lower-level function.

    Returns:
        A dictionary containing the number of inserted rows per table.

    Raises:
        SyntheticDataAlreadyPresentError: If the database already contains
            synthetic seed data.
        SyntheticSeedFailedError: If the database rejects an insert or the
            commit (including deferred constraint checks).
        ValueError: If the generated data contains invalid tables or rows.
    """
    try:
        async with session_factory() as session, session.begin():
            await configure_transaction_context(session)
            await acquire_seed_lock(session)
            if await has_existing_synthetic_data(session):
                raise SyntheticDataAlreadyPresentError(
                    "Synthetic data already exists in the database. "
                    "Run `make clean` to reset the database before seeding again."
                )
            inserted_counts = await insert_synthetic_rows(
                session,
                generated_data,
            )
            # Validate deferred triggers now, then restore DEFERRED mode so
            # outer savepoint-wrapped test transactions can still tear down cleanly.
            await session.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
            await session.execute(text("SET CONSTRAINTS ALL DEFERRED"))
        # Exiting session.begin() commits the transaction.
        # Deferred database constraints are checked at this point.
    except DBAPIError as exc:
        # exc.orig holds the driver's message (e.g. the trigger's RAISE text),
        # which is more useful to the CLI user than SQLAlchemy's wrapper.
        raise SyntheticSeedFailedError(
            f"Synthetic seed failed and nothing was saved: {exc.orig or exc}"
        ) from exc

    return inserted_counts


async def seed_synthetic_database(
    *,
    allow_staging: bool = False,
    **generator_options: Any,
) -> dict[str, int]:
    """Generate synthetic data and insert it using application DB settings.

    Environment validation happens before creating the database engine,
    ensuring that seeding cannot connect to a database in a prohibited
    environment.

    Keyword arguments are passed directly to generator.generate().
    For example:
        seed=42
        organizations=2
        advisors_per_org=3
        clients_per_advisor=5

    Returns:
        A dictionary containing the number of inserted rows per table.

    Raises:
        SeedingNotAllowedError: If the current environment does not allow
            synthetic data seeding.
        SyntheticDataAlreadyPresentError: If synthetic data already exists.
        SyntheticSeedFailedError: If the database rejects the seed
            transaction.
        ValueError: If generator options or generated data are invalid.
    """
    validate_seeding_environment(settings.ENVIRONMENT, allow_staging=allow_staging)

    generated_data = generate(**generator_options)

    database_engine = build_async_engine(
        settings.sqlalchemy_database_uri,
        pool_size=1,
        max_overflow=0,
    )

    try:
        session_factory = build_session_factory(database_engine)

        return await write_synthetic_data(
            session_factory,
            generated_data,
        )
    finally:
        await database_engine.dispose()
