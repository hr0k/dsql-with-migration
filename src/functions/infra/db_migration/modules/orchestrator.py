import logging
from pathlib import Path

from aws_lambda_powertools import Logger

from dsql_migrate import apply
from dsql_migrate.db import connect
from settings import env

logger = Logger(level=env.LOG_LEVEL)

# Lambda のパッケージ（CodeUri）に入っているマイグレーション
MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"


def run_migrations():
    """DBマイグレーションを実行する（本体は Layer の dsql_migrate。CLI と同じ動き）

    Returns
    -------
    dict
        マイグレーションの結果情報
    """
    # dsql_migrate は標準の logging に出す。Lambda のルートロガーは WARNING なので、INFO も出るようにする
    logging.getLogger("dsql_migrate").setLevel(env.LOG_LEVEL)

    with connect() as conn:
        result = apply(conn, MIGRATIONS_DIR)

    applied_count = len(result.applied)
    return {
        "success": True,
        "applied_count": applied_count,
        "skipped_count": result.skipped,
        "total_migrations": result.total,
        "message": f"Applied {applied_count}, skipped {result.skipped} migration(s)",
    }
