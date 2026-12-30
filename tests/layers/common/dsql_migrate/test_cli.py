"""python -m dsql_migrate のテスト（終了コードは CI やデプロイの手順を止めるかどうかに使う）"""

import re
from datetime import UTC, datetime

import pytest

from dsql_migrate import apply, cli
from dsql_migrate.files import discover, new_migration


@pytest.fixture
def run(db, migrations_dir, mocker):
    connect = mocker.patch.object(cli, "connect", return_value=db)

    def _run(*args: str) -> int:
        return cli.main([*args, "--migrations-dir", str(migrations_dir), "--endpoint", "cluster.example"])

    _run.connect = connect
    return _run


class TestStatusCheck:
    def test_zero_when_everything_is_applied(self, run, db, migrations_dir, write, capsys):
        write("001_a.sql", "CREATE TABLE a (id INT);")
        apply(db, migrations_dir)

        assert run("status", "--check") == 0
        assert "applied" in capsys.readouterr().out

    def test_nonzero_when_pending(self, run, write):
        write("001_a.sql", "CREATE TABLE a (id INT);")

        assert run("status", "--check") == 1
        assert run("status") == 0  # --check なしでは止めない

    def test_nonzero_when_failed_or_modified(self, run, db, migrations_dir, write, capsys):
        write("001_a.sql", "CREATE TABLE a (id INT);")
        write("002_b.sql", "CREATE TABLE b (id INT);")
        apply(db, migrations_dir)
        db.migrations["001"]["checksum"] = "old"
        db.migrations["002"].update(status="failed", error_message="boom")

        assert run("status", "--check") == 1
        out = capsys.readouterr().out
        assert re.search(r"^001\s+modified", out, re.MULTILINE)
        assert re.search(r"^002\s+failed", out, re.MULTILINE)
        assert "boom" in out


def test_endpoint_argument_overrides_environment(run, write, monkeypatch):
    monkeypatch.setenv("DSQL_CLUSTER_ENDPOINT", "from-env.example")
    write("001_a.sql", "SELECT 1;")

    run("status", "--region", "us-west-2")

    run.connect.assert_called_once_with(endpoint="cluster.example", region="us-west-2")


def test_apply_failure_exits_nonzero(run, db, write):
    write("001_a.sql", "CREATE TABLE a (id INT);")
    db.on_user_statement = lambda sql: (_ for _ in ()).throw(RuntimeError("boom"))

    assert run("apply") == 1


def test_dry_run_prints_statements_without_applying(run, db, write, capsys):
    write("001_ab.sql", "CREATE TABLE a (id INT);\nCREATE TABLE b (id INT);\n")

    assert run("apply", "--dry-run") == 0

    out = capsys.readouterr().out
    assert "[2/2] CREATE TABLE b (id INT)" in out
    assert db.user_statements == []


class TestCheckFiles:
    def test_detects_duplicate_versions_and_bad_files(self, migrations_dir, write, capsys):
        write("20261227153000_a.sql", "SELECT 1;")
        write("20261227153000_b.sql", "SELECT 2;")
        write("20261227153001_Bad-Name.sql", "SELECT 3;")
        write("20261399000000_bad_date.sql", "SELECT 4;")
        write("20261227153002_empty.sql", "-- まだ書いていない\n")
        write("20261227153003_open_quote.sql", "SELECT 'abc;\n")

        assert cli.main(["check-files", "--migrations-dir", str(migrations_dir)]) == 1

        out = capsys.readouterr().out
        assert "バージョンが重複しています: 20261227153000" in out
        assert "20261227153001_Bad-Name.sql: ファイル名" in out
        assert "20261399000000_bad_date.sql: バージョンが日時として正しくありません" in out
        assert "20261227153002_empty.sql: 実行する文がありません" in out
        assert "20261227153003_open_quote.sql: 1 行目の文字列が閉じていません" in out

    def test_repository_migrations_pass(self):
        """リポジトリのマイグレーションが通ること（CI でも同じ検査を流す）"""
        assert cli.main(["check-files"]) == 0


def test_versions_sort_legacy_before_timestamps(migrations_dir, write):
    """001〜005 と日時形式が混在しても、文字列の順で 005 の後ろに日時形式が来る"""
    for name in ("20261227153000_c.sql", "005_b.sql", "001_a.sql"):
        write(name, "SELECT 1;")

    assert [m.version for m in discover(migrations_dir)] == ["001", "005", "20261227153000"]


def test_new_creates_timestamped_file_that_check_files_accepts_once_filled(migrations_dir):
    path = new_migration(migrations_dir, "Add likes to posts", now=datetime(2026, 12, 27, 15, 30, tzinfo=UTC))

    assert path.name == "20261227153000_add_likes_to_posts.sql"
    path.write_text(path.read_text(encoding="utf-8") + "CREATE TABLE likes (id INT);\n", encoding="utf-8")
    assert cli.main(["check-files", "--migrations-dir", str(migrations_dir)]) == 0


def test_new_rejects_description_without_ascii(migrations_dir):
    assert cli.main(["new", "いいねを追加", "--migrations-dir", str(migrations_dir)]) == 1
    assert list(migrations_dir.iterdir()) == []
