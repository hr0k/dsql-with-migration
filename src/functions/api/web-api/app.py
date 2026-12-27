import json
import os
from http import HTTPStatus

from aws_lambda_powertools import Logger, Metrics, Tracer, single_metric
from aws_lambda_powertools.event_handler import APIGatewayRestResolver, Response, content_types
from aws_lambda_powertools.logging import correlation_paths
from aws_lambda_powertools.metrics import MetricUnit

from routes import hello
from settings import env

logger = Logger()
tracer = Tracer()
metrics = Metrics()

app = APIGatewayRestResolver(strip_prefixes=[f"/{env.ENVIRONMENT}"])

# 段階的デプロイの切り戻し用アラームが見るメトリクス（template.yaml の WebApiServerErrorsAlarm と名前・ディメンションをそろえる）
SERVER_ERRORS_METRIC = "ServerErrors"
FUNCTION_VERSION_DIMENSION = "function_version"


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

    return Response(
        status_code=result["statusCode"],
        content_type=content_types.APPLICATION_JSON,
        body=result["body"],
    )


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
        response = app.resolve(event, context)
    except Exception as e:
        logger.exception("Unhandled exception in API handler")
        response = {
            "statusCode": HTTPStatus.INTERNAL_SERVER_ERROR,
            "body": json.dumps({"message": "Internal server error", "error": str(e)}),
        }

    if response["statusCode"] >= HTTPStatus.INTERNAL_SERVER_ERROR:
        record_server_error()
    return response


def record_server_error() -> None:
    """
    5xx を返したことを、動いている Lambda の版ごとに記録する。

    例外を捕まえて 500 を返すと Lambda の Errors には数えられないため、
    段階的デプロイの切り戻し用アラームはこのメトリクスで新しい版の失敗を見る。
    ほかのメトリクスとディメンションが違うので single_metric で別に書き出す（service ディメンションは自動で付く）。
    """
    with single_metric(
        name=SERVER_ERRORS_METRIC, unit=MetricUnit.Count, value=1, namespace=metrics.namespace
    ) as metric:
        metric.add_dimension(
            name=FUNCTION_VERSION_DIMENSION,
            # Lambda が設定する実行中の版（エイリアス経由でも版の番号。ローカルでは未設定）
            value=os.environ.get("AWS_LAMBDA_FUNCTION_VERSION", "$LATEST"),
        )
