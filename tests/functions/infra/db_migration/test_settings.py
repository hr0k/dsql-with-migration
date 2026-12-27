"""settings（マイグレーション Lambda の設定）のテスト"""


def test_default_constants():
    """マイグレーションの状態の値・リトライの設定が今の値であること"""
    from settings import const

    assert const.MIGRATION_STATUS_SUCCESS == "success"
    assert const.MIGRATION_STATUS_FAILED == "failed"
    assert const.CHUNK_SIZE == 4096
    assert const.TIMESTAMP_FORMAT == "%Y-%m-%d %H:%M:%S"
    assert const.MAX_RETRY_ATTEMPTS == 5
    assert const.INITIAL_BACKOFF_SECONDS == 0.25
    assert const.MAX_BACKOFF_SECONDS == 3.0


def test_env_overrides(monkeypatch):
    """LOG_LEVEL などは環境変数から読む（大文字小文字は区別しない）"""
    from settings import EnvSettings

    monkeypatch.setenv("log_level", "DEBUG")
    monkeypatch.setenv("STACK_NAME", "my-stack")

    env = EnvSettings(_env_file=None)

    assert env.LOG_LEVEL == "DEBUG"
    assert env.STACK_NAME == "my-stack"


def test_env_defaults(monkeypatch):
    """環境変数がなければ既定値を使う"""
    from settings import EnvSettings

    for name in ("LOG_LEVEL", "POWERTOOLS_SERVICE_NAME", "POWERTOOLS_METRICS_NAMESPACE", "STACK_NAME"):
        monkeypatch.delenv(name, raising=False)

    env = EnvSettings(_env_file=None)

    assert env.LOG_LEVEL == "INFO"
    assert env.POWERTOOLS_SERVICE_NAME == "dsql-app"
    assert env.POWERTOOLS_METRICS_NAMESPACE == "DSQLApp"
    assert env.STACK_NAME == "dsql-app"
