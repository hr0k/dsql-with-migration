"""Web API のエントリーポイントのテスト

段階的デプロイの切り戻しは、新しい版が 5xx を返したことを示すメトリクス（版ごと）で判断する。
DB に届かないときに 5xx を返すこと、5xx のときに template.yaml のアラームと同じ形でメトリクスが出ることを確かめる。
"""

import json
from dataclasses import dataclass

import pytest

NAMESPACE = "test-stack-metrics"
SERVICE = "test-stack"


@dataclass
class FakeLambdaContext:
    function_name: str = "test-stack-WebApiFunction"
    function_version: str = "7"
    memory_limit_in_mb: int = 256
    invoked_function_arn: str = "arn:aws:lambda:ap-northeast-1:123456789012:function:test-stack-WebApiFunction:live"
    aws_request_id: str = "test-request-id"


@pytest.fixture
def web_api(monkeypatch):
    monkeypatch.setenv("POWERTOOLS_SERVICE_NAME", SERVICE)
    monkeypatch.setenv("POWERTOOLS_TRACE_DISABLED", "1")
    monkeypatch.setenv("AWS_LAMBDA_FUNCTION_VERSION", "7")
    import app

    monkeypatch.setattr(app.metrics, "namespace", NAMESPACE)
    return app


def hello_event():
    return {
        "resource": "/{environment}/{proxy+}",
        "path": "/dev/hello",
        "httpMethod": "GET",
        "headers": {},
        "queryStringParameters": None,
        "pathParameters": {"environment": "dev", "proxy": "hello"},
        "requestContext": {"requestId": "test-request-id", "stage": "v1"},
        "body": None,
        "isBase64Encoded": False,
    }


def server_error_metrics(output: str) -> list[dict]:
    """標準出力に書き出された EMF のうち ServerErrors を含むものを返す"""
    blobs = []
    for line in output.splitlines():
        try:
            blob = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(blob, dict) and "ServerErrors" in blob:
            blobs.append(blob)
    return blobs


def test_hello_returns_5xx_and_records_server_error_when_dsql_is_unreachable(web_api, mocker, capsys):
    mocker.patch("routes.hello.get_dsql_connection", side_effect=Exception("Connection failed"))

    response = web_api.lambda_handler(hello_event(), FakeLambdaContext())

    assert response["statusCode"] == 500
    [blob] = server_error_metrics(capsys.readouterr().out)
    # template.yaml の WebApiServerErrorsAlarm（Namespace・MetricName・Dimensions）と一致すること
    [directive] = blob["_aws"]["CloudWatchMetrics"]
    assert directive["Namespace"] == NAMESPACE
    assert directive["Metrics"] == [{"Name": "ServerErrors", "Unit": "Count"}]
    assert sorted(directive["Dimensions"][0]) == ["function_version", "service"]
    assert blob["function_version"] == "7"
    assert blob["service"] == SERVICE
    assert blob["ServerErrors"] == [1.0]


def test_unhandled_exception_returns_500_and_records_server_error(web_api, mocker, capsys):
    mocker.patch.object(web_api.app, "resolve", side_effect=RuntimeError("boom"))

    response = web_api.lambda_handler(hello_event(), FakeLambdaContext())

    assert response["statusCode"] == 500
    assert len(server_error_metrics(capsys.readouterr().out)) == 1


def test_hello_does_not_record_server_error_on_success(web_api, mocker, capsys):
    mock_conn = mocker.MagicMock()
    mock_conn.__enter__.return_value = mock_conn
    mock_cursor = mock_conn.cursor.return_value
    mock_cursor.__enter__.return_value = mock_cursor
    mock_cursor.fetchone.return_value = ("PostgreSQL 16.1",)
    mocker.patch("routes.hello.get_dsql_connection", return_value=mock_conn)

    response = web_api.lambda_handler(hello_event(), FakeLambdaContext())

    assert response["statusCode"] == 200
    assert json.loads(response["body"])["message"] == "Hello from DSQL!"
    assert server_error_metrics(capsys.readouterr().out) == []
