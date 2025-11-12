"""
Web API Lambda Handler
Lambda Powertoolsを使用したAPI Gateway統合
"""

import json

from aws_lambda_powertools import Logger, Metrics, Tracer
from aws_lambda_powertools.event_handler import APIGatewayRestResolver
from aws_lambda_powertools.logging import correlation_paths
from aws_lambda_powertools.metrics import MetricUnit

from routes import hello
from settings import HTTPStatus, settings

# Lambda Powertools初期化
logger = Logger()
tracer = Tracer()
metrics = Metrics()

# API Resolverの初期化（環境別パスプレフィックスを削除）
app = APIGatewayRestResolver(strip_prefixes=[settings.api_path_prefix])


@app.get("/hello")
@tracer.capture_method
def get_hello():
    """
    GET /hello エンドポイント
    DSQL接続テストを実行
    """
    logger.info("Processing /hello request")
    metrics.add_metric(name="HelloRequests", unit=MetricUnit.Count, value=1)

    result = hello.handler(app.current_event, app.lambda_context)

    # メトリクスを記録
    if result["statusCode"] == HTTPStatus.OK:
        metrics.add_metric(name="HelloSuccess", unit=MetricUnit.Count, value=1)
    else:
        metrics.add_metric(name="HelloFailure", unit=MetricUnit.Count, value=1)

    return result["body"]


@app.get("/health")
@tracer.capture_method
def health_check():
    """
    GET /health ヘルスチェックエンドポイント
    """
    logger.info("Health check called")
    metrics.add_metric(name="HealthCheckRequests", unit=MetricUnit.Count, value=1)

    return {"status": "healthy", "service": "web-api"}


@logger.inject_lambda_context(correlation_id_path=correlation_paths.API_GATEWAY_REST)
@tracer.capture_lambda_handler
@metrics.log_metrics(capture_cold_start_metric=True)
def lambda_handler(event, context):
    """
    Lambda エントリーポイント

    Lambda Powertools機能:
    - 構造化ログ (JSON形式、correlation ID付き)
    - X-Ray トレーシング
    - CloudWatch メトリクス (コールドスタート含む)
    """
    try:
        return app.resolve(event, context)
    except Exception as e:
        logger.exception("Unhandled exception in API handler")
        return {
            "statusCode": HTTPStatus.INTERNAL_SERVER_ERROR,
            "body": json.dumps({"message": "Internal server error", "error": str(e)}),
        }
