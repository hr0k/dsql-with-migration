"""Global Test Fixtures

このconftest.pyはプロジェクト全体のテスト設定を管理します。
モジュールレベルでsys.pathを設定することで、テストモジュールのインポート前に
必要なパスが確実に追加されます。
"""

import os
import sys
from pathlib import Path

import pytest

# プロジェクトルートからの相対パスを設定（モジュールレベルで実行）
_project_root = Path(__file__).parent.parent
_paths_to_add = [
    _project_root / "src" / "layers" / "common",  # dsql.* modules
    _project_root / "src" / "functions" / "api" / "web-api",  # routes.* modules
]

for _path in _paths_to_add:
    _path_str = str(_path)
    if _path_str not in sys.path:
        sys.path.insert(0, _path_str)


@pytest.fixture(scope="session")
def aws_credentials():
    """Mock AWS credentials for moto"""
    os.environ["AWS_ACCESS_KEY_ID"] = "testing"
    os.environ["AWS_SECRET_ACCESS_KEY"] = "testing"
    os.environ["AWS_SECURITY_TOKEN"] = "testing"
    os.environ["AWS_SESSION_TOKEN"] = "testing"
    os.environ["AWS_DEFAULT_REGION"] = "ap-northeast-1"
