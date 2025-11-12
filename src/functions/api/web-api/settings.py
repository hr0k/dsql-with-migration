"""
Web API Settings
Pydanticを使用した環境変数と定数の定義
"""

from enum import IntEnum

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from dsql.settings import DSQLSettings


class HTTPStatus(IntEnum):
    """HTTPステータスコード定数"""

    OK = 200
    CREATED = 201
    NO_CONTENT = 204
    BAD_REQUEST = 400
    UNAUTHORIZED = 401
    FORBIDDEN = 403
    NOT_FOUND = 404
    INTERNAL_SERVER_ERROR = 500
    BAD_GATEWAY = 502
    SERVICE_UNAVAILABLE = 503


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

    # AWS Configuration
    AWS_REGION: str = Field(default="us-east-1", description="AWS Region")
    ENVIRONMENT: str = Field(default="dev", description="デプロイ環境 (dev, stg, prod等)")

    # DSQL Configuration
    DSQL_CLUSTER_ENDPOINT: str = Field(default="", description="DSQLクラスターエンドポイント")

    # CORS設定
    CORS_ALLOW_ORIGINS: str = Field(default="*", description="CORS許可オリジン (カンマ区切り)")
    CORS_ALLOW_METHODS: str = Field(default="GET,POST,PUT,DELETE,OPTIONS", description="CORS許可メソッド")


class ConstSettings(BaseModel):
    """定数設定（全てアッパースネークケース）"""

    # CORSプリフライトキャッシュ時間(秒)
    CORS_MAX_AGE: int = 86400

    # API制限設定
    REQUEST_TIMEOUT_SECONDS: int = 30
    MAX_RESPONSE_SIZE_BYTES: int = 6 * 1024 * 1024  # 6MB (API Gatewayの制限)


class WebApiSettings:
    """
    Web API設定クラス
    環境変数(env)と定数(const)を明確に分離
    """

    def __init__(self):
        # DSQLSettingsから環境変数を継承
        self._dsql_settings = DSQLSettings()
        self.env = EnvSettings()
        self.const = ConstSettings()

    @property
    def api_path_prefix(self) -> str:
        """API Gatewayのパスプレフィックス"""
        return f"/{self.env.ENVIRONMENT}"

    @property
    def cors_origins_list(self) -> list[str]:
        """CORS許可オリジンをリストとして取得"""
        return [origin.strip() for origin in self.env.CORS_ALLOW_ORIGINS.split(",")]


# グローバル設定インスタンス
settings = WebApiSettings()
