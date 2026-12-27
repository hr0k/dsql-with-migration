"""app（マイグレーション Lambda の入口）のテスト"""

import pytest


@pytest.fixture
def app(mocker):
    import app

    mocker.patch.object(app, "helper")
    mocker.patch.object(app, "run_migrations", return_value={"success": True, "applied_count": 1})
    return app


@pytest.mark.parametrize("request_type", ["Create", "Update", "Delete"])
def test_custom_resource_event_goes_to_crhelper(app, request_type):
    """RequestType があれば CloudFormation カスタムリソースとして crhelper に渡し、何も返さない"""
    event = {"RequestType": request_type}
    context = object()

    assert app.lambda_handler(event, context) is None

    app.helper.assert_called_once_with(event, context)
    app.run_migrations.assert_not_called()


def test_manual_invocation_runs_migrations(app):
    """RequestType がなければ手動実行として、マイグレーションを実行して結果を返す"""
    assert app.lambda_handler({}, None) == {"success": True, "applied_count": 1}

    app.run_migrations.assert_called_once_with()
    app.helper.assert_not_called()


def test_manual_invocation_propagates_errors(app):
    """手動実行での失敗は例外として出す"""
    app.run_migrations.side_effect = Exception("Migration failed: boom")

    with pytest.raises(Exception, match="boom"):
        app.lambda_handler({"foo": "bar"}, None)


def test_app_uses_cfn_handlers_helper(mocker):
    """app の helper は handlers.cfn_handlers で作った crhelper のもの"""
    import app
    import handlers.cfn_handlers

    assert app.helper is handlers.cfn_handlers.helper
