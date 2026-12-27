"""modules.migration_executor（適用の判定・適用・結果の記録）のテスト

今の動きを固定するためのテスト（#17 の作り直しで動きが変わっていないかを確かめる）。
「今の動き」と書いたものには、望ましくない可能性がある動きも含む（既知の不具合は Issue #39。直すときはテストも合わせて変える）。
"""

import hashlib

import pytest

FIXED_TIMESTAMP = "2026-01-02 03:04:05"


@pytest.fixture
def executor(mocker):
    import modules.migration_executor

    mocker.patch.object(modules.migration_executor, "get_timestamp", return_value=FIXED_TIMESTAMP)
    mocker.patch.object(modules.migration_executor, "calculate_execution_time_ms", return_value=42)
    return modules.migration_executor


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _normalize(sql: str) -> str:
    return " ".join(sql.split())


# ---------------------------------------------------------------------------
# should_apply_migration
# ---------------------------------------------------------------------------
class TestShouldApplyMigration:
    def test_new_migration(self, executor, mock_cursor, make_migration):
        """記録がなければ適用する"""
        migration = make_migration("001_create_users.sql", "CREATE TABLE users (id INT);")
        mock_cursor.fetchone.return_value = None

        result = executor.should_apply_migration(mock_cursor, migration)

        assert result == (True, "New migration: 001_create_users.sql")
        assert mock_cursor.execute.call_args.args[1] == ("001",)

    def test_applied_with_same_checksum_is_skipped(self, executor, mock_cursor, make_migration):
        """成功済みでチェックサムが同じなら飛ばす"""
        sql = "CREATE TABLE users (id INT);"
        migration = make_migration("001_create_users.sql", sql)
        mock_cursor.fetchone.return_value = ("success", _sha256(sql), migration["filename"])

        result = executor.should_apply_migration(mock_cursor, migration)

        assert result == (False, "Already applied: 001_create_users.sql")
        mock_cursor.execute.assert_called_once()  # 記録の読み出しだけで、何も消さない

    def test_applied_but_modified_raises(self, executor, mock_cursor, make_migration):
        """成功済みのファイルが書き換えられていたらエラー（forward-only: 新しいマイグレーションを作らせる）"""
        migration = make_migration("001_create_users.sql", "CREATE TABLE users (id INT, name TEXT);")
        mock_cursor.fetchone.return_value = ("success", _sha256("old"), migration["filename"])

        with pytest.raises(Exception, match=r"001_create_users\.sql has been modified after being applied") as e:
            executor.should_apply_migration(mock_cursor, migration)

        assert "forward-only" in str(e.value)
        mock_cursor.execute.assert_called_once()  # 記録の読み出しだけで、何も消さない

    def test_failed_with_same_checksum_is_retried(self, executor, mock_cursor, make_migration):
        """失敗済みでファイルが同じなら、そのまま再実行する（失敗の記録は消さない）"""
        sql = "CREATE TABLE users (id INT);"
        migration = make_migration("001_create_users.sql", sql)
        mock_cursor.fetchone.return_value = ("failed", _sha256(sql), migration["filename"])

        result = executor.should_apply_migration(mock_cursor, migration)

        assert result == (True, "Retrying failed migration: 001_create_users.sql")
        mock_cursor.execute.assert_called_once()  # 記録の読み出しだけで、何も消さない

    def test_failed_and_modified_deletes_record_then_retries(self, executor, mock_cursor, make_migration):
        """失敗済みでファイルが直されていたら、失敗の記録を消してから再実行する

        今の動き（既知の不具合 #39）: DELETE はこのカーソルで実行するだけで、ここではコミットしない
        （同じトランザクションのまま apply_migration の最初の文に進む）。
        """
        migration = make_migration("001_create_users.sql", "CREATE TABLE users (id INT);")
        mock_cursor.fetchone.return_value = ("failed", _sha256("old"), migration["filename"])

        result = executor.should_apply_migration(mock_cursor, migration)

        assert result == (True, "Retrying modified failed migration: 001_create_users.sql")
        assert mock_cursor.execute.call_count == 2  # 読み出しと削除
        mock_cursor.execute.assert_called_with(
            "DELETE FROM schema_migrations WHERE version = %s AND status = %s",
            ("001", "failed"),
        )


# ---------------------------------------------------------------------------
# apply_migration
# ---------------------------------------------------------------------------
@pytest.fixture
def call_log(mock_conn, mock_cursor):
    """cursor.execute と conn.commit / rollback の呼ばれた順番を記録する"""
    log: list[tuple] = []
    mock_cursor.execute.side_effect = lambda sql, *args: log.append(("execute", sql))
    mock_conn.commit.side_effect = lambda: log.append(("commit",))
    mock_conn.rollback.side_effect = lambda: log.append(("rollback",))
    return log


class TestApplyMigration:
    def test_executes_each_statement_and_commits_each(
        self, executor, mocker, mock_conn, mock_cursor, make_migration, call_log
    ):
        """`;` で文に分け、行コメント（`--` で始まる行）と空行を除き、1 文ずつ実行してコミットする"""
        sql = (
            "-- ユーザー\n"
            "CREATE TABLE users (\n"
            "    id INT PRIMARY KEY, -- 行の途中のコメントは残る\n"
            "    name TEXT\n"
            ");\n"
            "\n"
            "  -- インデックス\n"
            "CREATE INDEX ASYNC idx_users_name ON users (name);\n"
        )
        migration = make_migration("001_create_users.sql", sql)
        record = mocker.patch.object(executor, "record_migration_result")

        executor.apply_migration(mock_conn, mock_cursor, migration)

        assert call_log == [
            ("execute", "CREATE TABLE users (\n    id INT PRIMARY KEY, -- 行の途中のコメントは残る\n    name TEXT\n)"),
            ("commit",),
            ("execute", "CREATE INDEX ASYNC idx_users_name ON users (name)"),
            ("commit",),
        ]
        record.assert_called_once_with(mock_conn, mock_cursor, migration, _sha256(sql), "success", FIXED_TIMESTAMP, 42)
        mock_conn.rollback.assert_not_called()

    def test_semicolon_in_comment_splits_statement(
        self, executor, mocker, mock_conn, mock_cursor, make_migration, call_log
    ):
        """今の動き（既知の不具合 #39）: コメントの中の `;` でも文を分ける（コメントの残りが SQL として送られる）"""
        migration = make_migration("001_a.sql", "-- メモ; あとで直す\nCREATE TABLE a (id INT);\n")
        mocker.patch.object(executor, "record_migration_result")

        executor.apply_migration(mock_conn, mock_cursor, migration)

        assert [entry[1] for entry in call_log if entry[0] == "execute"] == ["あとで直す\nCREATE TABLE a (id INT)"]

    def test_semicolon_in_string_literal_splits_statement(
        self, executor, mocker, mock_conn, mock_cursor, make_migration, call_log
    ):
        """今の動き（既知の不具合 #39）: 文字列リテラルの中の `;` でも文を分ける"""
        migration = make_migration("001_a.sql", "INSERT INTO t (v) VALUES ('a;b');\n")
        mocker.patch.object(executor, "record_migration_result")

        executor.apply_migration(mock_conn, mock_cursor, migration)

        assert [entry[1] for entry in call_log if entry[0] == "execute"] == ["INSERT INTO t (v) VALUES ('a", "b')"]

    def test_already_exists_is_recorded_as_success(
        self, executor, mocker, mock_conn, mock_cursor, make_migration, call_log
    ):
        """ "already exists" のエラーは、ロールバックしてから成功として記録し、例外を出さない

        今の動き（既知の不具合 #39）: そのエラーが出た文より後ろの文は実行しないまま、ファイル全体を成功として記録する。
        """
        sql = "CREATE TABLE a (id INT);\nCREATE TABLE b (id INT);\nCREATE TABLE c (id INT);\n"
        migration = make_migration("001_abc.sql", sql)
        record = mocker.patch.object(executor, "record_migration_result")

        def execute(stmt, *args):
            call_log.append(("execute", stmt))
            if stmt.startswith("CREATE TABLE b"):
                raise Exception('relation "b" Already Exists')

        mock_cursor.execute.side_effect = execute

        executor.apply_migration(mock_conn, mock_cursor, migration)

        assert call_log == [
            ("execute", "CREATE TABLE a (id INT)"),
            ("commit",),
            ("execute", "CREATE TABLE b (id INT)"),
            ("rollback",),
        ]
        record.assert_called_once_with(mock_conn, mock_cursor, migration, _sha256(sql), "success", FIXED_TIMESTAMP, 42)

    def test_other_error_is_recorded_as_failed_and_reraised(
        self, executor, mocker, mock_conn, mock_cursor, make_migration
    ):
        """その他のエラーは、ロールバックし、機密情報を伏せたメッセージで失敗として記録してから例外を出す"""
        sql = "CREATE TABLE a (id INT);\nCREATE TABLE b (id INT);\n"
        migration = make_migration("001_ab.sql", sql)
        record = mocker.patch.object(executor, "record_migration_result")
        original = Exception("syntax error near password=hunter2")
        mock_cursor.execute.side_effect = original

        with pytest.raises(Exception, match=r"^Migration failed: syntax error near password=\*\*\*$") as e:
            executor.apply_migration(mock_conn, mock_cursor, migration)

        assert e.value.__cause__ is original
        assert mock_cursor.execute.call_count == 1  # 最初の文で止まる
        mock_conn.commit.assert_not_called()
        mock_conn.rollback.assert_called_once()
        record.assert_called_once_with(
            mock_conn,
            mock_cursor,
            migration,
            _sha256(sql),
            "failed",
            FIXED_TIMESTAMP,
            42,
            "syntax error near password=***",
        )

    def test_failure_to_record_success_is_recorded_as_failed(
        self, executor, mocker, mock_conn, mock_cursor, make_migration
    ):
        """今の動き（既知の不具合 #39）: 文はすべて成功しても、成功の記録に失敗すると、失敗として記録し直して例外を出す"""
        migration = make_migration("001_a.sql", "CREATE TABLE a (id INT);\n")
        record = mocker.patch.object(
            executor, "record_migration_result", side_effect=[Exception("insert failed"), None]
        )

        with pytest.raises(Exception, match=r"^Migration failed: insert failed$"):
            executor.apply_migration(mock_conn, mock_cursor, migration)

        assert [c.args[4] for c in record.call_args_list] == ["success", "failed"]
        assert record.call_args.args[7] == "insert failed"


# ---------------------------------------------------------------------------
# record_migration_result
# ---------------------------------------------------------------------------
class TestRecordMigrationResult:
    def test_upserts_and_commits(self, executor, mock_conn, mock_cursor, make_migration):
        """version が記録済みでも上書きし（失敗の後の再実行）、コミットする"""
        migration = make_migration("001_a.sql")

        executor.record_migration_result(mock_conn, mock_cursor, migration, "sum", "failed", "t", 7, "err")

        sql, params = mock_cursor.execute.call_args.args
        normalized = _normalize(sql)
        assert "ON CONFLICT (version) DO UPDATE SET" in normalized
        assert "status = EXCLUDED.status" in normalized
        assert "checksum = EXCLUDED.checksum" in normalized
        assert params == ("001", "001_a.sql", "sum", "failed", "t", 7, "err", FIXED_TIMESTAMP)
        mock_conn.commit.assert_called_once()

    def test_rolls_back_and_reraises_on_error(self, executor, mock_conn, mock_cursor, make_migration):
        """記録に失敗したらロールバックし、同じ例外を出す（コミットしない）"""
        migration = make_migration("001_a.sql")
        error = RuntimeError("password=secret connection lost")
        mock_cursor.execute.side_effect = error

        with pytest.raises(RuntimeError) as e:
            executor.record_migration_result(mock_conn, mock_cursor, migration, "sum", "success", "t", 1)

        assert e.value is error
        mock_conn.rollback.assert_called_once()
        mock_conn.commit.assert_not_called()
