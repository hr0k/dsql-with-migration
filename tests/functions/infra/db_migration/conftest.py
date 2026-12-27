"""マイグレーション Lambda（src/functions/infra/db_migration）のテスト用の設定

マイグレーション Lambda と Web API の Lambda は、どちらも最上位に `settings` と `app` という名前のモジュールを持つ
（マイグレーション側にはさらに `modules` / `handlers` がある）。Lambda では関数ごとに別の環境で動くのでぶつからないが、
pytest では 1 つのプロセスで読み込むため、先に読み込まれた方が `sys.modules` に残り、もう一方がそれを使ってしまう。
pyproject.toml の pythonpath には Web API 側（src/functions/api/web-api）が入っている。

そこで、このディレクトリのテストでは、テストごとに次のようにする（自動で使う fixture）。

1. ぶつかる名前（settings / app / modules.* / handlers.*）を `sys.modules` から一時的に外し、
   マイグレーション Lambda のディレクトリを `sys.path` の先頭に入れる
2. テストの中で `import modules.xxx` などをすると、マイグレーション Lambda 側のモジュールが新しく読み込まれる
3. テストが終わったら、このテスト中に読み込んだ分を外し、外していた元のモジュールと `sys.path` を戻す

こうすると、テストの実行順（Web API のテストが先か後か）に関係なく、それぞれが自分のモジュールを使える。
テストファイルの最上位では、マイグレーション Lambda のモジュールを import しないこと（収集時に読み込まれ、
上の切り替えの外で `sys.modules` に残ってしまうため）。fixture の中や、テスト関数の中で読み込む。
"""

import importlib
import logging
import sys
from pathlib import Path

import pytest

MIGRATION_LAMBDA_DIR = Path(__file__).resolve().parents[4] / "src" / "functions" / "infra" / "db_migration"

# Lambda ごとに中身が違う、最上位のモジュール名
_COLLIDING_TOP_LEVEL_NAMES = ("settings", "app", "modules", "handlers")


# crhelper の CfnResource()（handlers.cfn_handlers の読み込み時と呼び出し時）がレベルを書き換えるロガー。"" はルート
_LOGGERS_CHANGED_BY_CRHELPER = ("", "boto", "boto3", "botocore", "urllib3")


def _is_colliding(name: str) -> bool:
    top = name.split(".", 1)[0]
    return top in _COLLIDING_TOP_LEVEL_NAMES


@pytest.fixture(autouse=True)
def _isolate_migration_lambda_modules():
    """テストのあいだだけ、マイグレーション Lambda の settings / modules / handlers / app を読み込めるようにする"""
    saved_modules = {name: mod for name, mod in sys.modules.items() if _is_colliding(name)}
    for name in saved_modules:
        del sys.modules[name]
    saved_path = list(sys.path)
    sys.path.insert(0, str(MIGRATION_LAMBDA_DIR))
    importlib.invalidate_caches()
    try:
        yield
    finally:
        for name in [name for name in sys.modules if _is_colliding(name)]:
            del sys.modules[name]
        sys.modules.update(saved_modules)
        sys.path[:] = saved_path
        importlib.invalidate_caches()


@pytest.fixture(autouse=True)
def _restore_log_levels():
    """crhelper が変えたログレベルを戻し、後で実行するテストに影響を残さない

    crhelper はハンドラーを増減しない（レベルを変えるだけ）ので、戻すのはレベルだけ。
    ルートのハンドラーは pytest がテストの段階ごとに付け外しするので、ここでは触らない。
    """
    levels = {name: logging.getLogger(name).level for name in _LOGGERS_CHANGED_BY_CRHELPER}
    try:
        yield
    finally:
        for name, level in levels.items():
            logging.getLogger(name).setLevel(level)


@pytest.fixture
def mock_cursor(mocker):
    """DB カーソルのモック（`with conn.cursor() as cursor` でも使える）"""
    cursor = mocker.MagicMock(name="cursor")
    cursor.__enter__.return_value = cursor
    cursor.__exit__.return_value = False
    return cursor


@pytest.fixture
def mock_conn(mocker, mock_cursor):
    """DB 接続のモック（`with get_dsql_connection() as conn` でも使える）"""
    conn = mocker.MagicMock(name="conn")
    conn.__enter__.return_value = conn
    conn.__exit__.return_value = False
    conn.cursor.return_value = mock_cursor
    return conn


@pytest.fixture
def make_migration(tmp_path):
    """マイグレーションファイルを作り、get_migration_files() と同じ形の dict を返す"""

    def _make(filename: str = "001_create_users.sql", sql: str = "CREATE TABLE users (id INT);\n") -> dict:
        path = tmp_path / filename
        path.write_text(sql, encoding="utf-8")
        return {"version": path.stem.split("_")[0], "filename": path.name, "path": path}

    return _make
