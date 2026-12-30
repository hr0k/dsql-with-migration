"""dsql_migrate の例外"""


class MigrationError(Exception):
    """マイグレーションを続けられない（ファイル・記録・実行の問題）"""


class LockError(MigrationError):
    """ほかの実行がロックを持っている、またはロックを失った"""
