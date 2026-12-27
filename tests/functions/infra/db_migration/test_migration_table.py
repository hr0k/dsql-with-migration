"""modules.migration_table（schema_migrations テーブル）のテスト"""

import pytest


@pytest.fixture
def migration_table():
    import modules.migration_table

    return modules.migration_table


def _normalize(sql: str) -> str:
    return " ".join(sql.split())


class TestInitMigrationTable:
    def test_creates_table_if_not_exists(self, migration_table, mock_cursor):
        """CREATE TABLE IF NOT EXISTS schema_migrations を 1 回だけ実行し、コミットはしない"""
        migration_table.init_migration_table(mock_cursor)

        mock_cursor.execute.assert_called_once()
        sql = _normalize(mock_cursor.execute.call_args.args[0])
        assert sql.startswith("CREATE TABLE IF NOT EXISTS schema_migrations (")
        for column in (
            "version VARCHAR(255) PRIMARY KEY",
            "filename VARCHAR(255) NOT NULL",
            "checksum VARCHAR(64) NOT NULL",
            "status VARCHAR(20) NOT NULL",
            "executed_at TIMESTAMP",
            "execution_time_ms INTEGER",
            "error_message TEXT",
            "created_at TIMESTAMP",
        ):
            assert column in sql


class TestGetMigrationStatus:
    def test_returns_dict_when_recorded(self, migration_table, mock_cursor):
        """status / checksum / filename を辞書にして返す"""
        mock_cursor.fetchone.return_value = ("success", "abc123", "001_create_users.sql")

        result = migration_table.get_migration_status(mock_cursor, "001")

        assert result == {"status": "success", "checksum": "abc123", "filename": "001_create_users.sql"}
        sql, params = mock_cursor.execute.call_args.args
        assert _normalize(sql) == (
            "SELECT status, checksum, filename FROM schema_migrations WHERE version = %s "
            "ORDER BY executed_at DESC LIMIT 1"
        )
        assert params == ("001",)

    def test_returns_none_when_not_recorded(self, migration_table, mock_cursor):
        """まだ実行していない version は None"""
        mock_cursor.fetchone.return_value = None

        assert migration_table.get_migration_status(mock_cursor, "999") is None
