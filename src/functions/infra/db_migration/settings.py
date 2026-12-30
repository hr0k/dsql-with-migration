from pydantic import Field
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


env = EnvSettings()

# 公開インターフェース
__all__ = ["env"]
