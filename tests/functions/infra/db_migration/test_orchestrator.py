"""modules.orchestrator（Lambda から dsql_migrate を呼ぶ入口）のテスト"""

from tests.layers.common.dsql_migrate.conftest import FakeDsql


def test_applies_packaged_migrations_with_library(mocker):
    """Lambda のパッケージに入る migrations を、CLI と同じライブラリで流し、件数を CloudFormation 向けに返す"""
    import modules.orchestrator

    db = FakeDsql()
    mocker.patch.object(modules.orchestrator, "connect", return_value=db)

    first = modules.orchestrator.run_migrations()
    second = modules.orchestrator.run_migrations()

    total = len(list(modules.orchestrator.MIGRATIONS_DIR.glob("*.sql")))
    assert total >= 5
    assert first == {
        "success": True,
        "applied_count": total,
        "skipped_count": 0,
        "total_migrations": total,
        "message": f"Applied {total}, skipped 0 migration(s)",
    }
    assert second["applied_count"] == 0
    assert second["skipped_count"] == total
    assert all(row["status"] == "success" for row in db.migrations.values())
