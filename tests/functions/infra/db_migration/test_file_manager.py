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
        """中身の SHA-256（16 進の小文字 64 文字）を返す"""
        path = tmp_path / "001_a.sql"
        path.write_bytes(b"CREATE TABLE a (id INT);\n")

        assert file_manager.calculate_checksum(path) == hashlib.sha256(b"CREATE TABLE a (id INT);\n").hexdigest()

    def test_file_larger_than_chunk(self, tmp_path, file_manager):
        """CHUNK_SIZE（4096 バイト）ごとに読んでも、全体の SHA-256 と同じになる"""
        data = b"x" * 10_000 + b"end"
        path = tmp_path / "big.sql"
        path.write_bytes(data)

        assert file_manager.calculate_checksum(str(path)) == hashlib.sha256(data).hexdigest()

    def test_empty_file(self, tmp_path, file_manager):
        """空のファイルは空のバイト列の SHA-256 になる"""
        path = tmp_path / "empty.sql"
        path.write_bytes(b"")

        assert file_manager.calculate_checksum(path) == hashlib.sha256(b"").hexdigest()

    def test_changes_on_one_byte_difference(self, tmp_path, file_manager):
        """書き換えの検出に使うので、空白 1 つの違いでも値が変わる"""
        a = tmp_path / "a.sql"
        b = tmp_path / "b.sql"
        a.write_bytes(b"CREATE TABLE a (id INT);")
        b.write_bytes(b"CREATE TABLE a (id INT); ")

        assert file_manager.calculate_checksum(a) != file_manager.calculate_checksum(b)


class TestGetMigrationFiles:
    def test_repository_migrations_in_order(self, file_manager):
        """実際の migrations ディレクトリの .sql を、ファイル名の順に返す"""
        migrations = file_manager.get_migration_files()

        assert [m["version"] for m in migrations] == ["001", "002", "003", "004", "005"]
        assert migrations[0]["filename"] == "001_create_users_table.sql"
        assert all(m["path"].is_file() for m in migrations)

    def test_missing_directory_returns_empty(self, fake_lambda_dir, file_manager):
        """migrations ディレクトリがなければ空のリストを返す"""
        assert file_manager.get_migration_files() == []

    def test_only_sql_files_and_version_prefix(self, fake_lambda_dir, file_manager):
        """.sql だけを対象にし、version はファイル名の最初の `_` より前の部分"""
        migrations_dir = fake_lambda_dir / "migrations"
        migrations_dir.mkdir()
        (migrations_dir / "002_add_index_to_users.sql").write_text("SELECT 1;")
        (migrations_dir / "001_create_users.sql").write_text("SELECT 1;")
        (migrations_dir / "README.md").write_text("doc")
        (migrations_dir / "003_draft.sql.bak").write_text("SELECT 1;")

        migrations = file_manager.get_migration_files()

        assert migrations == [
            {
                "version": "001",
                "filename": "001_create_users.sql",
                "path": migrations_dir / "001_create_users.sql",
            },
            {
                "version": "002",
                "filename": "002_add_index_to_users.sql",
                "path": migrations_dir / "002_add_index_to_users.sql",
            },
        ]

    def test_sorted_by_filename_string(self, fake_lambda_dir, file_manager):
        """今の動き: 数値ではなく文字列で並べる。番号の桁をそろえないと 10 が 2 より先になる"""
        migrations_dir = fake_lambda_dir / "migrations"
        migrations_dir.mkdir()
        for name in ("2_b.sql", "10_c.sql", "1_a.sql"):
            (migrations_dir / name).write_text("SELECT 1;")

        assert [m["version"] for m in file_manager.get_migration_files()] == ["10", "1", "2"]

    def test_version_without_underscore(self, fake_lambda_dir, file_manager):
        """今の動き: `_` がなければ拡張子を除いた名前全体が version になる"""
        migrations_dir = fake_lambda_dir / "migrations"
        migrations_dir.mkdir()
        (migrations_dir / "006.sql").write_text("SELECT 1;")

        assert file_manager.get_migration_files()[0]["version"] == "006"
