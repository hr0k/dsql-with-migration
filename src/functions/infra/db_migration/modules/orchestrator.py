import logging
from pathlib import Path

from aws_lambda_powertools import Logger

from dsql_migrate import apply
from dsql_migrate.db import connect
from settings import env

logger = Logger(level=env.LOG_LEVEL)

# Lambda のパッケージ（CodeUri）に入っているマイグレーション
MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"

# Lambda の制限時間（template.yaml の Timeout: 300 秒）に合わせる。ジョブ待ちは制限時間より前に打ち切って
# ロックを放し、途中で止められてロックが残っても、ロールバックで呼び直される前後に期限が切れるようにする
JOB_TIMEOUT_SECONDS = 240
LOCK_TTL_SECONDS = 300


def run_migrations():
    """DBマイグレーションを実行する（本体は Layer の dsql_migrate。CLI と同じ動き）

    Returns
    -------
    dict
        マイグレーションの結果情報
    """
    # dsql_migrate は標準の logging に出す。Lambda のルートロガーは WARNING なので、INFO も出るようにする
    logging.getLogger("dsql_migrate").setLevel(env.LOG_LEVEL.upper())

    with connect() as conn:
        result = apply(conn, MIGRATIONS_DIR, job_timeout_seconds=JOB_TIMEOUT_SECONDS, lock_ttl_seconds=LOCK_TTL_SECONDS)

    applied_count = len(result.applied)
    return {
        "success": True,
        "applied_count": applied_count,
        "skipped_count": result.skipped,
        "total_migrations": result.total,
        "message": f"Applied {applied_count}, skipped {result.skipped} migration(s)",
    }
