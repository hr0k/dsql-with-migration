"""app（マイグレーション Lambda の入口）のテスト

CloudFormation カスタムリソースのイベントを入口から流し、crhelper が CloudFormation に返す応答を確かめる
（HTTP の送信とマイグレーションの実行だけをモックにする）。
"""

import json

import pytest


@pytest.fixture
def app(monkeypatch, mocker):
    # boto3 のクライアントを作らせない（リージョンの設定がない環境でも動くようにする）
    monkeypatch.setenv("AWS_SAM_LOCAL", "true")
    import app
    import handlers.cfn_handlers

    mocker.patch.object(handlers.cfn_handlers, "run_migrations", return_value={"success": True})
    return app


@pytest.fixture
def run_migrations(app):
    import handlers.cfn_handlers

    return handlers.cfn_handlers.run_migrations


@pytest.fixture
def send_to_cfn(app, mocker):
    """CloudFormation へ応答を送る HTTPS 接続のモック"""
    return mocker.patch("crhelper.utils.HTTPSConnection")


def _invoke(app, mocker, request_type: str):
    event = {
        "RequestType": request_type,
        "ResponseURL": "https://example.invalid/response",
        "StackId": "arn:aws:cloudformation:region:account:stack/test/id",
        "RequestId": "request-id",
        "LogicalResourceId": "Migration",
        "PhysicalResourceId": "physical-id",
    }
    context = mocker.Mock()
    # Delete のときに crhelper がログの配送を待って眠らない程度の残り時間
    context.get_remaining_time_in_millis.return_value = 60_000
    app.lambda_handler(event, context)


def _response(send_to_cfn) -> dict:
    return json.loads(send_to_cfn.return_value.request.call_args.kwargs["body"])


@pytest.mark.parametrize("request_type", ["Create", "Update"])
def test_create_and_update_run_migrations(app, mocker, run_migrations, send_to_cfn, request_type):
    """作成・更新ではマイグレーションを実行して SUCCESS を返す"""
    _invoke(app, mocker, request_type)

    run_migrations.assert_called_once_with()
    assert _response(send_to_cfn)["Status"] == "SUCCESS"


@pytest.mark.parametrize("request_type", ["Create", "Update"])
def test_migration_failure_is_reported_as_failed(app, mocker, run_migrations, send_to_cfn, request_type):
    """マイグレーションに失敗したら FAILED と理由を返し、デプロイを止める"""
    run_migrations.side_effect = Exception("Migration failed: boom")

    _invoke(app, mocker, request_type)

    response = _response(send_to_cfn)
    assert response["Status"] == "FAILED"
    assert response["Reason"] == "Migration failed: boom"


def test_delete_does_not_run_migrations(app, mocker, run_migrations, send_to_cfn):
    """スタックの削除ではマイグレーションを実行せず、SUCCESS を返して削除を進める"""
    _invoke(app, mocker, "Delete")

    run_migrations.assert_not_called()
    assert _response(send_to_cfn)["Status"] == "SUCCESS"
