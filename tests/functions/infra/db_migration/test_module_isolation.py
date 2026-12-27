"""マイグレーション Lambda と Web API の Lambda で、同じ名前のモジュールがぶつからないことのテスト

conftest.py の切り替えが効いているかを確かめる。
"""

from pathlib import Path

from .conftest import MIGRATION_LAMBDA_DIR


def test_settings_is_migration_lambda_one():
    """Web API 側の settings ではなく、マイグレーション Lambda の settings が読み込まれる"""
    import settings

    assert Path(settings.__file__).resolve() == MIGRATION_LAMBDA_DIR / "settings.py"
    assert hasattr(settings.const, "MIGRATION_STATUS_SUCCESS")


def test_modules_handlers_app_are_migration_lambda_ones():
    """modules / handlers / app もマイグレーション Lambda のディレクトリから読み込まれる"""
    import app
    import handlers.cfn_handlers
    import modules.orchestrator

    assert Path(app.__file__).resolve() == MIGRATION_LAMBDA_DIR / "app.py"
    assert Path(handlers.cfn_handlers.__file__).resolve() == MIGRATION_LAMBDA_DIR / "handlers" / "cfn_handlers.py"
    assert Path(modules.orchestrator.__file__).resolve() == MIGRATION_LAMBDA_DIR / "modules" / "orchestrator.py"


def test_settings_is_not_layer_settings():
    """共通レイヤーの dsql.settings とは別物として読み込まれる"""
    import dsql.settings
    import settings

    assert settings is not dsql.settings
