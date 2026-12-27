"""handlers.cfn_handlers（CloudFormation カスタムリソースの処理）のテスト"""

import pytest


@pytest.fixture
def cfn_handlers(mocker):
    import handlers.cfn_handlers

    mocker.patch.object(handlers.cfn_handlers, "run_migrations", return_value={"success": True})
    return handlers.cfn_handlers


def test_handlers_are_registered_to_helper(cfn_handlers):
    """作成・更新・削除の処理が crhelper に登録されている"""
    helper = cfn_handlers.helper

    assert helper._create_func is cfn_handlers.create
    assert helper._update_func is cfn_handlers.update
    assert helper._delete_func is cfn_handlers.delete


@pytest.mark.parametrize("handler_name", ["create", "update"])
def test_create_and_update_run_migrations(cfn_handlers, handler_name):
    """作成（初回デプロイ）と更新ではマイグレーションを実行し、その結果を返す"""
    handler = getattr(cfn_handlers, handler_name)

    assert handler({"RequestType": handler_name.capitalize()}, None) == {"success": True}
    cfn_handlers.run_migrations.assert_called_once_with()


@pytest.mark.parametrize("handler_name", ["create", "update"])
def test_create_and_update_propagate_errors(cfn_handlers, handler_name):
    """マイグレーションの失敗はそのまま例外として出す（crhelper が FAILED を返す）"""
    cfn_handlers.run_migrations.side_effect = Exception("Migration failed: boom")
    handler = getattr(cfn_handlers, handler_name)

    with pytest.raises(Exception, match="Migration failed: boom"):
        handler({"RequestType": handler_name.capitalize()}, None)


def test_delete_does_nothing(cfn_handlers):
    """削除では何もしない（マイグレーションを実行しない）"""
    assert cfn_handlers.delete({"RequestType": "Delete"}, None) == {}
    cfn_handlers.run_migrations.assert_not_called()
