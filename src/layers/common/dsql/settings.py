"""Application Settings Module using Pydantic Settings"""

import os
from pathlib import Path

from pydantic import BaseModel, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class EnvSettings(BaseSettings):
    """環境変数設定（全てアッパースネークケース）"""

    model_config = SettingsConfigDict(
        env_file=".env" if Path(".env").exists() else None,
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        validate_default=False,
    )

    # AWS Configuration
    AWS_REGION: str = Field(default="us-east-1", description="AWS Region")
    AWS_PROFILE: str | None = Field(
        default=None, description="AWS Profile for local development"
    )

    # DSQL Configuration
    DSQL_CLUSTER_ENDPOINT: str = Field(
        default="", description="DSQL Cluster Endpoint (required for runtime)"
    )

    @field_validator("DSQL_CLUSTER_ENDPOINT")
    @classmethod
    def validate_endpoint(cls, v: str) -> str:
        """Validate DSQL endpoint is set in Lambda environment"""
        # Skip validation in test environment
        if os.environ.get("PYTEST_CURRENT_TEST"):
            return v
        # Lambda環境ではAWS_LAMBDA_FUNCTION_NAMEが設定される
        if os.environ.get("AWS_LAMBDA_FUNCTION_NAME") and not v:
            raise ValueError(
                "DSQL_CLUSTER_ENDPOINT is required in Lambda environment"
            )
        return v

    # Lambda Powertools
    POWERTOOLS_SERVICE_NAME: str = Field(default="dsql-app", description="Service name for Lambda Powertools")
    POWERTOOLS_METRICS_NAMESPACE: str = Field(default="DSQLApp", description="CloudWatch Metrics namespace")
    LOG_LEVEL: str = Field(default="INFO", description="Log level")


class ConstSettings(BaseModel):
    """定数設定（全てアッパースネークケース）"""

    # Database Configuration
    DB_NAME: str = "postgres"
    DB_USER: str = "admin"
    DB_TOKEN_EXPIRY_SECONDS: int = 900
    DB_SSL_MODE: str = "require"


class DSQLSettings:
    """
    DSQL設定クラス
    環境変数(env)と定数(const)を明確に分離
    """

    def __init__(self):
        self.env = EnvSettings()
        self.const = ConstSettings()


# Global settings instance
settings = DSQLSettings()
