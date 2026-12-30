"""Aurora DSQL のマイグレーション（ライブラリ）

CLI（python -m dsql_migrate）とマイグレーション Lambda の両方から使う。ログは標準の logging に出す。
"""

from dsql_migrate.errors import LockError, MigrationError
from dsql_migrate.runner import ApplyResult, apply, dry_run, status

__all__ = ["ApplyResult", "LockError", "MigrationError", "apply", "dry_run", "status"]
