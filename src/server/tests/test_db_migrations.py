import asyncio

import pytest
from alembic import command
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from db_helpers import alembic_config, run_sql

pytestmark = pytest.mark.db


def query(url: str, statement: str) -> list[tuple]:
    async def _run() -> list[tuple]:
        engine = create_async_engine(url, poolclass=NullPool)
        try:
            async with engine.connect() as connection:
                return [tuple(row) for row in (await connection.execute(text(statement))).all()]
        finally:
            await engine.dispose()

    return asyncio.run(_run())


COLUMNS_SQL = (
    "SELECT column_name, data_type, is_nullable, column_default FROM information_schema.columns "
    "WHERE table_name = 'release_plans' ORDER BY ordinal_position"
)


def test_upgrade_creates_release_plans_columns(migrated_db):
    rows = {r[0]: r for r in query(migrated_db, COLUMNS_SQL)}
    assert list(rows) == ["id", "name", "created_at", "updated_at", "project_type", "project_name", "state", "owner_id"]
    assert rows["id"][1] == "integer"
    assert "nextval" in rows["id"][3]
    for name in ("name", "project_type", "project_name"):
        assert rows[name][1] == "text"
    for name in ("created_at", "updated_at"):
        assert rows[name][1] == "timestamp with time zone"
        assert rows[name][3] == "now()"
    assert rows["state"][1] == "jsonb"
    assert rows["owner_id"][1] == "integer"
    assert all(r[2] == "NO" for r in rows.values())


def test_upgrade_creates_updated_at_index(migrated_db):
    rows = query(migrated_db, "SELECT indexdef FROM pg_indexes WHERE indexname = 'ix_release_plans_updated_at_id'")
    assert len(rows) == 1
    assert "updated_at DESC, id DESC" in rows[0][0]


def test_downgrade_drops_table_and_upgrade_restores_it(migrated_db):
    config = alembic_config(migrated_db)
    try:
        command.downgrade(config, "base")
        assert query(migrated_db, "SELECT to_regclass('release_plans')") == [(None,)]
    finally:
        command.upgrade(config, "head")
    assert query(migrated_db, "SELECT to_regclass('release_plans')") == [("release_plans",)]


OWNER_FK_SQL = "SELECT confdeltype::text FROM pg_constraint WHERE conname = 'fk_release_plans_owner_id_users'"
NULLABLE_SQL = (
    "SELECT is_nullable FROM information_schema.columns "
    "WHERE table_name = 'release_plans' AND column_name = 'owner_id'"
)
VERSION_SQL = "SELECT version_num FROM alembic_version"
SHARES_TABLE_SQL = "SELECT to_regclass('release_plan_shares')::text"


@pytest.fixture()
def before_required_owner(clean_db):
    """The emptied database one revision before owners became required;
    restored to the latest revision afterwards."""
    config = alembic_config(clean_db)
    command.downgrade(config, "0001")
    try:
        yield clean_db, config
    finally:
        run_sql(clean_db, "DELETE FROM release_plans")
        command.upgrade(config, "head")


def insert_plan(url: str, name: str, owner: str) -> None:
    run_sql(
        url,
        "INSERT INTO release_plans (name, project_type, project_name, state, owner_id) "
        f"VALUES ('{name}', 'cloud', 'P', '{{}}', {owner})",
    )


def test_downgrade_makes_the_owner_optional_again(before_required_owner):
    url, _ = before_required_owner
    assert query(url, NULLABLE_SQL) == [("YES",)]
    assert query(url, OWNER_FK_SQL) == [("n",)]  # SET NULL
    assert query(url, SHARES_TABLE_SQL) == [(None,)]


def test_upgrade_with_owned_plans_requires_the_owner_and_cascades(before_required_owner):
    url, config = before_required_owner
    insert_plan(url, "owned", "1")
    command.upgrade(config, "head")
    assert query(url, NULLABLE_SQL) == [("NO",)]
    assert query(url, OWNER_FK_SQL) == [("c",)]  # CASCADE
    assert query(url, "SELECT name, owner_id FROM release_plans") == [("owned", 1)]


def test_upgrade_with_plans_without_an_owner_fails_with_the_count_and_changes_nothing(before_required_owner):
    url, config = before_required_owner
    insert_plan(url, "owned", "1")
    insert_plan(url, "a", "NULL")
    insert_plan(url, "b", "NULL")
    with pytest.raises(RuntimeError, match=r"2 release plan\(s\) have no owner.*set owner_id.*delete"):
        command.upgrade(config, "head")
    assert query(url, VERSION_SQL) == [("0001",)]
    assert query(url, NULLABLE_SQL) == [("YES",)]
    assert query(url, OWNER_FK_SQL) == [("n",)]
    assert query(url, SHARES_TABLE_SQL) == [(None,)]
    assert query(url, "SELECT name, owner_id FROM release_plans ORDER BY name") == [("a", None), ("b", None), ("owned", 1)]


def test_deleting_a_user_deletes_their_plans_only(clean_db):
    run_sql(clean_db, "INSERT INTO users (sub, email, name) VALUES ('other', 'o@example.com', 'Other')")
    insert_plan(clean_db, "mine", "1")
    insert_plan(clean_db, "theirs", "2")
    run_sql(clean_db, "DELETE FROM users WHERE id = 1")
    assert query(clean_db, "SELECT name FROM release_plans") == [("theirs",)]


def test_upgrade_creates_the_shares_table(migrated_db):
    columns = query(
        migrated_db,
        "SELECT column_name, data_type, is_nullable, column_default FROM information_schema.columns "
        "WHERE table_name = 'release_plan_shares' ORDER BY ordinal_position",
    )
    assert columns == [
        ("plan_id", "integer", "NO", None),
        ("user_id", "integer", "NO", None),
        ("access", "character varying", "NO", None),
        ("created_at", "timestamp with time zone", "NO", "now()"),
    ]
    constraints = dict(
        query(
            migrated_db,
            "SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint "
            "WHERE conrelid = 'release_plan_shares'::regclass",
        )
    )
    definitions = sorted(constraints.values())
    assert "ck_release_plan_shares_access" in constraints
    assert "PRIMARY KEY (plan_id, user_id)" in definitions
    assert "FOREIGN KEY (plan_id) REFERENCES release_plans(id) ON DELETE CASCADE" in definitions
    assert "FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE" in definitions
    assert query(
        migrated_db, "SELECT count(*) FROM pg_indexes WHERE indexname = 'ix_release_plan_shares_user_id'"
    ) == [(1,)]
