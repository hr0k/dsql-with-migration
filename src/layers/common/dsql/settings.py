import os
from pathlib import Path

from pydantic import BaseModel, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class EnvSettings(BaseSettings):
    """環境変数"""

    model_config = SettingsConfigDict(
        env_file=".env" if Path(".env").exists() else None,
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        validate_default=False,
    )

    AWS_REGION: str = Field(default="ap-northeast-1", description="AWSリージョン")
    AWS_PROFILE: str | None = Field(default=None, description="AWSプロファイル（ローカル開発用）")
    DSQL_CLUSTER_ENDPOINT: str = Field(default="", description="DSQLクラスターエンドポイント")
    DSQL_CLUSTER_ARN: str = Field(default="", description="DSQLクラスターARN")

    @field_validator("DSQL_CLUSTER_ENDPOINT")
    @classmethod
    def validate_endpoint(cls, value: str) -> str:
        if os.environ.get("PYTEST_CURRENT_TEST"):
            return value
        if os.environ.get("AWS_LAMBDA_FUNCTION_NAME") and not value:
            raise ValueError("DSQL_CLUSTER_ENDPOINT is required in Lambda environment")
        return value


class ConstSettings(BaseModel):
    """定数"""

    DB_NAME: str = "postgres"
    DB_USER: str = "admin"
    DB_TOKEN_EXPIRY_SECONDS: int = 900
    DB_SSL_MODE: str = "require"

    # クエリ実行のリトライ設定
    QUERY_RETRY_ATTEMPTS: int = 3
    QUERY_RETRY_MIN_WAIT: float = 0.2
    QUERY_RETRY_MAX_WAIT: int = 1
    QUERY_RETRY_MULTIPLIER: int = 2


env = EnvSettings()
const = ConstSettings()
