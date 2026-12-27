"""modules.file_manager（マイグレーションファイルの一覧とチェックサム）のテスト"""

import hashlib

import pytest


@pytest.fixture
def file_manager():
    import modules.file_manager

    return modules.file_manager


@pytest.fixture
def fake_lambda_dir(tmp_path, monkeypatch, file_manager):
    """get_migration_files() が見る場所（<Lambda のディレクトリ>/migrations）を tmp_path に向ける"""
    lambda_dir = tmp_path / "lambda"
    (lambda_dir / "modules").mkdir(parents=True)
    monkeypatch.setattr(file_manager, "__file__", str(lambda_dir / "modules" / "file_manager.py"))
    return lambda_dir


class TestCalculateChecksum:
    def test_returns_sha256_of_whole_file(self, tmp_path, file_manager):
        """CHUNK_SIZE ごとに読んでも、ファイル全体の SHA-256 になる

        値が変わると、適用済みのマイグレーションがすべて「書き換えられた」と判定されてデプロイが止まる。
        """
        data = b"x" * 10_000 + b"end"
        path = tmp_path / "big.sql"
        path.write_bytes(data)

        assert file_manager.calculate_checksum(str(path)) == hashlib.sha256(data).hexdigest()


class TestGetMigrationFiles:
    def test_repository_migrations_are_applicable_in_order(self, file_manager):
        """実際の migrations は、番号が重複せず、番号の順に適用される

        番号が重複すると 2 つ目が「適用後に書き換えられた」と判定され、順が崩れると前提のテーブルがないまま実行される。
        マイグレーションを足すだけではこのテストを直さなくてよい。
        """
        versions = [int(m["version"]) for m in file_manager.get_migration_files()]

        assert versions, "マイグレーションが 1 件も見つからない"
        assert versions == sorted(set(versions))

    def test_sorted_by_filename_string(self, fake_lambda_dir, file_manager):
        """今の動き（既知の不具合 #39）: 数値ではなく文字列で並べる。番号の桁をそろえないと 10 が 2 より先になる"""
        migrations_dir = fake_lambda_dir / "migrations"
        migrations_dir.mkdir()
        for name in ("2_b.sql", "10_c.sql", "1_a.sql"):
            (migrations_dir / name).write_text("SELECT 1;")

        assert [m["version"] for m in file_manager.get_migration_files()] == ["10", "1", "2"]
