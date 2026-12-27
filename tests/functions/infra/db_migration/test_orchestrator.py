"""modules.orchestrator（マイグレーション全体の流れ）のテスト"""

import pytest


@pytest.fixture
def orchestrator(mocker, mock_conn):
    """DB に触る関数をすべてモックにした orchestrator"""
    import modules.orchestrator

    mocker.patch.object(modules.orchestrator, "wait_for_dsql_ready")
    mocker.patch.object(modules.orchestrator, "get_dsql_connection", return_value=mock_conn)
    mocker.patch.object(modules.orchestrator, "init_migration_table")
    mocker.patch.object(modules.orchestrator, "get_migration_files", return_value=[])
    mocker.patch.object(modules.orchestrator, "should_apply_migration")
    mocker.patch.object(modules.orchestrator, "apply_migration")
    return modules.orchestrator


def _migrations(*versions: str) -> list[dict]:
    return [{"version": v, "filename": f"{v}_m.sql", "path": None} for v in versions]


class TestRunMigrations:
    def test_counts_applied_and_skipped(self, orchestrator, mock_conn, mock_cursor):
        """適用した数と飛ばした数を数えて返す"""
        migrations = _migrations("001", "002", "003")
        orchestrator.get_migration_files.return_value = migrations
        orchestrator.should_apply_migration.side_effect = [
            (False, "Already applied: 001_m.sql"),
            (True, "New migration: 002_m.sql"),
            (True, "New migration: 003_m.sql"),
        ]

        result = orchestrator.run_migrations()

        assert result == {
            "success": True,
            "applied_count": 2,
            "skipped_count": 1,
            "total_migrations": 3,
            "message": "Applied 2, skipped 1 migration(s)",
        }
        assert [c.args for c in orchestrator.should_apply_migration.call_args_list] == [
            (mock_cursor, m) for m in migrations
        ]
        assert [c.args for c in orchestrator.apply_migration.call_args_list] == [
            (mock_conn, mock_cursor, migrations[1]),
            (mock_conn, mock_cursor, migrations[2]),
        ]

    def test_stops_on_first_failure(self, orchestrator):
        """適用に失敗したら、その例外を出して後ろのマイグレーションには進まない"""
        migrations = _migrations("001", "002", "003")
        orchestrator.get_migration_files.return_value = migrations
        orchestrator.should_apply_migration.return_value = (True, "New migration")
        orchestrator.apply_migration.side_effect = [None, Exception("Migration failed: boom"), None]

        with pytest.raises(Exception, match="Migration failed: boom"):
            orchestrator.run_migrations()

        assert orchestrator.apply_migration.call_count == 2
        assert orchestrator.should_apply_migration.call_count == 2

    def test_modified_applied_migration_stops_run(self, orchestrator):
        """適用済みのファイルが書き換えられていたら（should_apply_migration の例外）そこで止まる"""
        orchestrator.get_migration_files.return_value = _migrations("001", "002")
        orchestrator.should_apply_migration.side_effect = Exception("has been modified after being applied")

        with pytest.raises(Exception, match="modified after being applied"):
            orchestrator.run_migrations()

        orchestrator.apply_migration.assert_not_called()
