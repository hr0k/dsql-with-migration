from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class EnvSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    LOG_LEVEL: str = Field(default="INFO")
    POWERTOOLS_SERVICE_NAME: str = Field(default="dsql-app")
    POWERTOOLS_METRICS_NAMESPACE: str = Field(default="DSQLApp")
    ENVIRONMENT: str = Field(default="dev")
    CORS_ALLOW_ORIGINS: str = Field(default="*")
    CORS_ALLOW_METHODS: str = Field(default="GET,POST,PUT,DELETE,OPTIONS")


class ConstSettings(BaseModel):
    CORS_MAX_AGE: int = 86400
    REQUEST_TIMEOUT_SECONDS: int = 30
    MAX_RESPONSE_SIZE_BYTES: int = 6 * 1024 * 1024


# グローバル設定インスタンス（直接インスタンス化）
# 環境変数(env)と定数(const)を明確に分離
env = EnvSettings()
const = ConstSettings()

# 公開インターフェース
__all__ = ["const", "env"]
