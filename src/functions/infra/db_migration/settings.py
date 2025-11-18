from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class EnvSettings(BaseSettings):
    """環境変数設定（全てアッパースネークケース）"""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Lambda Powertools
    LOG_LEVEL: str = Field(default="INFO", description="ログレベル")
    POWERTOOLS_SERVICE_NAME: str = Field(default="dsql-app", description="Lambda Powertoolsサービス名")
    POWERTOOLS_METRICS_NAMESPACE: str = Field(default="DSQLApp", description="CloudWatch Metricsネームスペース")

    # AWS環境変数
    STACK_NAME: str = Field(default="dsql-app", description="CloudFormationスタック名")


class ConstSettings(BaseModel):
    """定数設定（全てアッパースネークケース）"""

    # マイグレーションステータス
    MIGRATION_STATUS_SUCCESS: str = "success"
    MIGRATION_STATUS_FAILED: str = "failed"

    # ファイル処理
    CHUNK_SIZE: int = 4096
    TIMESTAMP_FORMAT: str = "%Y-%m-%d %H:%M:%S"

    # リトライ設定
    MAX_RETRY_ATTEMPTS: int = 5
    INITIAL_BACKOFF_SECONDS: float = 0.25
    MAX_BACKOFF_SECONDS: float = 3.0


env = EnvSettings()
const = ConstSettings()

# 公開インターフェース
__all__ = ["const", "env"]
