"""
Hello endpoint
DSQL接続テストを兼ねたサンプルエンドポイント
"""

from http import HTTPStatus

from aws_lambda_powertools import Logger
from aws_lambda_powertools.utilities.typing import LambdaContext

from dsql.dsql_client import get_dsql_connection

logger = Logger(child=True)


def handler(_event, _context: LambdaContext) -> dict:
    """
    /hello エンドポイントのハンドラー
    DSQLに接続してバージョン情報を取得
    """
    logger.info("Hello endpoint called")

    try:
        # DSQL接続テスト
        with get_dsql_connection() as conn, conn.cursor() as cursor:
            # バージョン情報を取得
            cursor.execute("SELECT version()")
            version = cursor.fetchone()

            logger.info(
                "Successfully connected to DSQL",
                extra={"extra_data": {"database_version": version[0] if version else "Unknown"}},
            )

            return {
                "statusCode": HTTPStatus.OK,
                "body": {
                    "message": "Hello from DSQL!",
                    "database_version": version[0] if version else "Unknown",
                },
            }

    except Exception as e:
        logger.exception("Failed to connect to DSQL")
        return {
            "statusCode": HTTPStatus.INTERNAL_SERVER_ERROR,
            "body": {"message": "Failed to connect to DSQL", "error": str(e)},
        }
