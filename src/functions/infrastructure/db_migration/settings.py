"""
DB Migration Settings
Pydanticを使用した環境変数と定数の定義
"""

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
    AWS_ACCOUNT_ID: str = Field(default="", description="AWSアカウントID")
    AWS_REGION: str = Field(default="us-east-1", description="AWSリージョン")

    # DSQL設定
    DSQL_CLUSTER_ENDPOINT: str = Field(default="", description="DSQLクラスターエンドポイント")
    DSQL_CLUSTER_ARN: str = Field(default="", description="DSQLクラスターARN")

    # Migration固有の環境変数
    MIGRATION_FUNCTION_NAME: str = Field(default="", description="マイグレーション実行Lambda関数名")
    SCHEDULER_ROLE_ARN: str = Field(default="", description="EventBridge Schedulerが使用するIAMロールARN")
    MIGRATION_FAIL_SAFE: bool = Field(default=False, description="マイグレーション失敗時にCloudFormationを失敗させないか")


class ConstSettings(BaseModel):
    """定数設定（全てアッパースネークケース）"""

    # マイグレーションステータス
    MIGRATION_STATUS_SUCCESS: str = "success"
    MIGRATION_STATUS_FAILED: str = "failed"

    # ファイル処理
    CHUNK_SIZE: int = 4096
    TIMESTAMP_FORMAT: str = "%Y-%m-%d %H:%M:%S"

    # リトライ設定
    MAX_RETRY_ATTEMPTS: int = 3
    INITIAL_BACKOFF_SECONDS: int = 3
    MAX_BACKOFF_SECONDS: int = 30

    # マイグレーション遅延実行
    INITIAL_MIGRATION_DELAY_MINUTES: int = 3


class MigrationSettings:
    """
    DB Migration設定クラス
    環境変数(env)と定数(const)を明確に分離
    """

    def __init__(self):
        self.env = EnvSettings()
        self.const = ConstSettings()


# グローバル設定インスタンス
settings = MigrationSettings()
