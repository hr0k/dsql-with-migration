"""同時実行を防ぐロックのテスト"""

import pytest

from dsql_migrate import LockError, MigrationError, apply
from dsql_migrate.lock import migration_lock

from .conftest import FakeSqlError


def test_second_runner_cannot_take_lock_while_held(db):
    with (
        migration_lock(db, owner="first", ttl_seconds=60),
        pytest.raises(LockError, match="first"),
        migration_lock(db, owner="second", ttl_seconds=60),
    ):
        pass
    assert db.lock is None


def test_expired_lock_is_taken_over(db):
    """前の実行が落ちて期限が切れたロックは引き継ぐ"""
    db.tables["schema_migrations_lock"] = {"id"}
    db.lock = {"owner": "crashed", "expires_at": 60}  # 放さずに落ちた実行のロック
    db.now = 61

    with migration_lock(db, owner="next", ttl_seconds=60):
        assert db.lock["owner"] == "next"


def test_concurrent_insert_conflict_is_reported_as_lock_error(db):
    """同時に行を作ろうとして相手が先にコミットした（一意制約違反）ときも「ほかの実行」とする"""
    original_execute = db.execute

    def execute(cursor, sql, params):
        original_execute(cursor, sql, params)
        if sql.startswith("INSERT INTO schema_migrations_lock"):
            db.lock = {"owner": "other", "expires_at": 1000}  # 相手が先にコミットした

    db.execute = execute

    with pytest.raises(LockError), migration_lock(db, owner="me", ttl_seconds=60):
        pass


def test_apply_refuses_to_run_while_locked(db, migrations_dir, write):
    write("001_a.sql", "CREATE TABLE a (id INT);")
    db.tables["schema_migrations_lock"] = {"id"}
    db.lock = {"owner": "other", "expires_at": 600}

    with pytest.raises(LockError):
        apply(db, migrations_dir)
    assert db.user_statements == []
    assert db.lock["owner"] == "other"  # 相手のロックは消さない


def test_lock_is_refreshed_while_running_and_released_on_failure(db, migrations_dir, write):
    write("001_ab.sql", "CREATE TABLE a (id INT);\nCREATE TABLE b (id INT);\n")
    expiries = []

    def handler(sql):
        expiries.append(db.lock["expires_at"])
        db.now += 100
        if sql.startswith("CREATE TABLE b"):
            raise FakeSqlError("boom")

    db.on_user_statement = handler

    with pytest.raises(MigrationError):
        apply(db, migrations_dir, lock_ttl_seconds=60)

    assert expiries[1] > expiries[0]  # 1 文目の後に延ばしている
    assert db.lock is None


def test_lost_lock_stops_the_run(db, migrations_dir, write):
    """期限が切れてほかの実行に取られたら、次の文に進まない"""
    write("001_ab.sql", "CREATE TABLE a (id INT);\nCREATE TABLE b (id INT);\n")

    def handler(sql):
        db.lock = {"owner": "other", "expires_at": 10_000}

    db.on_user_statement = handler

    with pytest.raises(LockError, match="ロックを失いました"):
        apply(db, migrations_dir)
    assert db.user_statements == ["CREATE TABLE a (id INT)"]
    assert db.lock["owner"] == "other"
