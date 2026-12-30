"""適用（apply）のテスト。偽の DSQL（conftest.FakeDsql）に対して流す"""

import hashlib
import logging

import pytest

from dsql_migrate import MigrationError, apply, dry_run, status

from .conftest import FakeSqlError, OccError

THREE = "CREATE TABLE a (id INT);\nCREATE TABLE b (id INT);\nCREATE TABLE c (id INT);\n"


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _fail_on(prefix: str, error: Exception | None = None):
    def handler(sql):
        if sql.startswith(prefix):
            raise error or FakeSqlError(f"boom at {prefix}")

    return handler


def test_applies_each_statement_in_its_own_transaction_and_records_success(db, migrations_dir, write):
    """1 文ずつ別のトランザクションで流し（偽の DB が DDL の混在を検査する）、全部終われば success"""
    write("001_abc.sql", THREE)
    write("20261227153000_d.sql", "CREATE TABLE d (id INT);")

    result = apply(db, migrations_dir)

    assert db.user_statements == [
        "CREATE TABLE a (id INT)",
        "CREATE TABLE b (id INT)",
        "CREATE TABLE c (id INT)",
        "CREATE TABLE d (id INT)",
    ]
    assert result.applied == ["001_abc.sql", "20261227153000_d.sql"]
    assert db.migrations["001"]["status"] == "success"
    assert db.migrations["001"]["statements_applied"] == 3
    assert db.migrations["001"]["checksum"] == _sha(THREE)
    assert db.lock is None  # 終わったらロックを放す
    # 2 回目は何もしない
    assert apply(db, migrations_dir).applied == []
    assert len(db.user_statements) == 4


def test_failure_records_progress_and_next_run_resumes_from_failed_statement(db, migrations_dir, write):
    """途中の文で失敗したら、そこまでの数と失敗を記録し、次はその文から続ける（流した文は流し直さない）"""
    write("001_abc.sql", THREE)
    db.on_user_statement = _fail_on("CREATE TABLE b", FakeSqlError("oops password=hunter2"))

    with pytest.raises(MigrationError, match=r"001_abc\.sql の 2 文目で失敗しました"):
        apply(db, migrations_dir)

    row = db.migrations["001"]
    assert row["status"] == "failed"
    assert row["statements_applied"] == 1
    assert row["error_message"] == "oops password=***"  # 機密情報は伏せて記録する
    assert db.user_statements == ["CREATE TABLE a (id INT)"]
    assert db.lock is None  # 失敗してもロックを放す

    db.on_user_statement = None
    apply(db, migrations_dir)

    assert db.user_statements == ["CREATE TABLE a (id INT)", "CREATE TABLE b (id INT)", "CREATE TABLE c (id INT)"]
    assert db.migrations["001"]["status"] == "success"
    assert db.migrations["001"]["error_message"] is None


def test_already_exists_error_is_a_failure(db, migrations_dir, write):
    """'already exists' を成功扱いにしない（以前は残りの文を流さずに success にしていた #39）"""
    write("001_abc.sql", THREE)
    db.on_user_statement = _fail_on("CREATE TABLE b", FakeSqlError('relation "b" already exists'))

    with pytest.raises(MigrationError):
        apply(db, migrations_dir)

    assert db.migrations["001"]["status"] == "failed"
    assert "CREATE TABLE c (id INT)" not in db.user_statements


def test_interrupted_run_left_in_progress_is_resumed(db, migrations_dir, write):
    """記録が in_progress のまま止まっていたら（プロセスが落ちた）、続きから流す"""
    write("001_abc.sql", THREE)
    apply(db, migrations_dir)  # テーブルを作るため
    db.migrations["001"].update(status="in_progress", statements_applied=2)
    db.user_statements.clear()

    apply(db, migrations_dir)

    assert db.user_statements == ["CREATE TABLE c (id INT)"]
    assert db.migrations["001"]["status"] == "success"


class TestChecksum:
    def _applied(self, db, migrations_dir, write, **row):
        write("001_abc.sql", THREE)
        apply(db, migrations_dir)
        db.migrations["001"].update(row)
        db.user_statements.clear()

    def test_modified_after_success_is_an_error(self, db, migrations_dir, write):
        self._applied(db, migrations_dir, write)
        write("001_abc.sql", THREE + "CREATE TABLE z (id INT);")

        with pytest.raises(MigrationError, match="適用した後に書き換えられています"):
            apply(db, migrations_dir)
        assert db.user_statements == []

    def test_failed_without_any_statement_may_be_rewritten_and_restarts(self, db, migrations_dir, write):
        """1 文も流さずに失敗したものは、直したファイルで最初から流せる（記録は消さずに上書きする）"""
        self._applied(db, migrations_dir, write, status="failed", statements_applied=0, checksum="old")

        apply(db, migrations_dir)

        assert db.user_statements == ["CREATE TABLE a (id INT)", "CREATE TABLE b (id INT)", "CREATE TABLE c (id INT)"]
        assert db.migrations["001"]["checksum"] == _sha(THREE)
        assert not any(
            entry[0] == "execute" and entry[1].startswith("DELETE FROM schema_migrations ") for entry in db.log
        )

    def test_partially_applied_and_rewritten_is_an_error(self, db, migrations_dir, write):
        self._applied(db, migrations_dir, write, status="failed", statements_applied=1, checksum="old")

        with pytest.raises(MigrationError, match="1 文目まで流した後に書き換えられています"):
            apply(db, migrations_dir)
        assert db.user_statements == []


def test_occ_conflict_retries_only_that_statement(db, migrations_dir, write):
    """OCC 競合はその文だけをやり直す（前の文を流し直さない）"""
    write("001_abc.sql", THREE)
    attempts = []

    def handler(sql):
        attempts.append(sql)
        if sql.startswith("CREATE TABLE b") and attempts.count(sql) < 3:
            raise OccError("conflict")

    db.on_user_statement = handler

    apply(db, migrations_dir)

    assert attempts == [
        "CREATE TABLE a (id INT)",
        "CREATE TABLE b (id INT)",
        "CREATE TABLE b (id INT)",
        "CREATE TABLE b (id INT)",
        "CREATE TABLE c (id INT)",
    ]
    assert db.migrations["001"]["status"] == "success"


def test_occ_conflict_on_commit_is_retried(db, migrations_dir, write):
    write("001_a.sql", "CREATE TABLE a (id INT);")
    applied = []
    db.on_user_statement = lambda sql: (
        applied.append(sql) or setattr(db, "occ_on_commit", 1 if len(applied) == 1 else 0)
    )

    apply(db, migrations_dir)

    assert applied == ["CREATE TABLE a (id INT)", "CREATE TABLE a (id INT)"]
    assert db.user_statements == ["CREATE TABLE a (id INT)"]


class TestAsyncIndex:
    SQL = "CREATE TABLE a (id INT);\nCREATE INDEX ASYNC i ON a (id);\nCREATE TABLE b (id INT);\n"

    def test_waits_for_job_before_next_statement(self, db, migrations_dir, write):
        write("001_a.sql", self.SQL)
        db.on_user_statement = lambda sql: "job-1" if "ASYNC" in sql else None

        apply(db, migrations_dir)

        assert db.wait_calls == ["job-1"]
        calls = [e[1] for e in db.log if e[0] == "execute"]
        wait_at = calls.index("CALL sys.wait_for_job(%s)")
        assert calls.index("CREATE INDEX ASYNC i ON a (id)") < wait_at < calls.index("CREATE TABLE b (id INT)")

    def test_keeps_waiting_while_job_is_still_running(self, db, migrations_dir, write):
        """wait_for_job が成功を返さず時間切れで戻ったら、sys.jobs を見て待ち直す"""
        write("001_a.sql", self.SQL)
        db.on_user_statement = lambda sql: "job-1" if "ASYNC" in sql else None
        db.wait_results["job-1"] = [False, True]
        db.jobs["job-1"] = "processing"

        apply(db, migrations_dir)

        assert db.wait_calls == ["job-1", "job-1"]
        assert db.migrations["001"]["status"] == "success"

    def test_failed_job_fails_the_migration_before_counting_the_statement(self, db, migrations_dir, write):
        """ジョブが失敗したら止め、その文は流した数に入れない（DROP INDEX してから流し直すため）"""
        write("001_a.sql", self.SQL)
        db.on_user_statement = lambda sql: "job-1" if "ASYNC" in sql else None
        db.wait_results["job-1"] = [False]
        db.jobs["job-1"] = "failed"

        with pytest.raises(MigrationError, match="DROP INDEX"):
            apply(db, migrations_dir)

        assert db.migrations["001"]["status"] == "failed"
        assert db.migrations["001"]["statements_applied"] == 1
        assert "CREATE TABLE b (id INT)" not in db.user_statements

    def test_index_that_already_exists_returns_no_job(self, db, migrations_dir, write):
        """IF NOT EXISTS で何も作らなかったとき（job_id が返らない）は待たない"""
        write("001_a.sql", "CREATE INDEX ASYNC IF NOT EXISTS i ON a (id);")

        apply(db, migrations_dir)

        assert db.wait_calls == []


def test_out_of_order_version_is_applied_with_warning(db, migrations_dir, write, caplog):
    """適用済みより古いバージョンが後から入ってきたら（hotfix など）、警告して流す"""
    write("20261201000000_a.sql", "CREATE TABLE a (id INT);")
    write("20261227000000_c.sql", "CREATE TABLE c (id INT);")
    apply(db, migrations_dir)
    write("20261215000000_b.sql", "CREATE TABLE b (id INT);")

    with caplog.at_level(logging.WARNING, logger="dsql_migrate"):
        result = apply(db, migrations_dir)

    assert result.applied == ["20261215000000_b.sql"]
    assert "20261215000000_b.sql は適用済みのものより古いバージョン" in caplog.text


def test_legacy_table_gets_statements_applied_column(db, migrations_dir, write):
    """以前の形の schema_migrations には列を足し、NULL は 0 とみなす（以前の success はそのまま）"""
    write("001_a.sql", "CREATE TABLE a (id INT);")
    write("002_b.sql", "CREATE TABLE b (id INT);")
    db.add_legacy_table(
        {"001": {"filename": "001_a.sql", "checksum": _sha("CREATE TABLE a (id INT);"), "status": "success"}}
    )

    apply(db, migrations_dir)

    assert "statements_applied" in db.tables["schema_migrations"]
    assert db.user_statements == ["CREATE TABLE b (id INT)"]


def test_status_and_dry_run_do_not_change_anything(db, migrations_dir, write):
    """status と --dry-run は読むだけ（テーブルも作らず、ロックも取らない）"""
    write("001_a.sql", "CREATE TABLE a (id INT);")
    db.add_legacy_table()

    items = dry_run(db, migrations_dir)
    rows = status(db, migrations_dir)

    assert [i.migration.filename for i in items] == ["001_a.sql"]
    assert [(r.filename, r.state) for r in rows] == [("001_a.sql", "pending")]
    assert db.user_statements == []
    assert db.lock is None
    assert "statements_applied" not in db.tables["schema_migrations"]
    assert all(e[0] != "execute" or e[1].lstrip().split()[0] in {"SELECT"} for e in db.log)
