import hashlib
import json
import re
import time
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

import boto3
from aws_lambda_powertools import Logger
from crhelper import CfnResource

from dsql.dsql_client import get_dsql_connection
from settings import settings

logger = Logger(level=settings.env.LOG_LEVEL)


def mask_sensitive_info(text: str) -> str:
    """ログ出力からトークンなどの機密情報をマスク"""
    if not isinstance(text, str):
        text = str(text)
    # パスワードパラメータをマスク
    text = re.sub(r"password=[^\s&]+", "password=***", text)
    # Action=DbConnect形式のトークンをマスク
    text = re.sub(r"Action=DbConnect[^\s]+", "Action=DbConnect***", text)
    # X-Amz-Signature をマスク
    text = re.sub(r"X-Amz-Signature=[a-f0-9]+", "X-Amz-Signature=***", text)
    return text


helper = CfnResource()
scheduler_client = boto3.client("scheduler")


def create_delayed_migration_schedule(delay_minutes: int | None = None):
    """EventBridge Schedulerで遅延実行をスケジュール"""
    if delay_minutes is None:
        delay_minutes = settings.const.INITIAL_MIGRATION_DELAY_MINUTES

    function_name = settings.env.MIGRATION_FUNCTION_NAME
    function_arn = f"arn:aws:lambda:{settings.env.AWS_REGION}:{settings.env.AWS_ACCOUNT_ID}:function:{function_name}"
    scheduler_role_arn = settings.env.SCHEDULER_ROLE_ARN
    schedule_name = f"{settings.env.STACK_NAME}-delayed-migration"

    schedule_time = datetime.now(UTC) + timedelta(minutes=delay_minutes)
    schedule_expression = f"at({schedule_time.strftime('%Y-%m-%dT%H:%M:%S')})"

    logger.info(f"Creating delayed migration schedule: {schedule_name}")
    logger.info(f"  Function ARN: {function_arn}")
    logger.info(f"  Role ARN: {scheduler_role_arn}")
    logger.info(f"  Scheduled time: {schedule_time.isoformat()}")

    # IAM eventual consistency対策でリトライ
    max_retries = 3
    backoff = 2

    for attempt in range(1, max_retries + 1):
        try:
            scheduler_client.create_schedule(
                Name=schedule_name,
                ScheduleExpression=schedule_expression,
                FlexibleTimeWindow={"Mode": "OFF"},
                Target={
                    "Arn": function_arn,
                    "RoleArn": scheduler_role_arn,
                    "Input": json.dumps({"source": "eventbridge-scheduler", "action": "migrate"}),
                },
                State="ENABLED",
                ActionAfterCompletion="DELETE",
            )
            logger.info(f"Successfully created schedule: {schedule_name} (attempt {attempt})")
            return {"schedule_name": schedule_name, "scheduled_time": schedule_time.isoformat()}
        except scheduler_client.exceptions.ConflictException:
            logger.info(f"Schedule {schedule_name} already exists, skipping creation")
            return {"schedule_name": schedule_name, "status": "already_exists"}
        except Exception as e:
            error_message = str(e)
            if "execution role" in error_message.lower() and attempt < max_retries:
                wait_time = backoff**attempt
                logger.info(f"Attempt {attempt}/{max_retries}: IAM role not ready. Waiting {wait_time}s...")
                time.sleep(wait_time)
            else:
                logger.error(f"Failed to create schedule after {attempt} attempts: {e}")
                raise


def wait_for_dsql_ready(max_attempts: int | None = None, allow_skip: bool = False):
    """DSQLクラスターの接続待機（3回までリトライ）"""
    if max_attempts is None:
        max_attempts = settings.const.MAX_RETRY_ATTEMPTS

    backoff = settings.const.INITIAL_BACKOFF_SECONDS

    for attempt in range(1, max_attempts + 1):
        try:
            logger.info(f"Attempt {attempt}/{max_attempts}: Testing DSQL connection...")
            with closing(get_dsql_connection()) as conn, closing(conn.cursor()) as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
            logger.info(f"✅ DSQL cluster ready (attempt {attempt})")
            return True
        except Exception as e:
            error_type = type(e).__name__
            error_msg = mask_sensitive_info(str(e))
            logger.error(f"❌ Attempt {attempt}/{max_attempts} failed: {error_type}: {error_msg}")

            if attempt == max_attempts:
                if allow_skip:
                    logger.warning(f"DSQL cluster not ready after {max_attempts} attempts. Skipping migration.")
                    return False
                logger.error(f"All {max_attempts} connection attempts failed. Raising exception for Lambda retry.")
                raise RuntimeError(
                    f"DSQL cluster not ready after {max_attempts} attempts. "
                    f"Last error: {error_type}: {error_msg}"
                ) from e

            wait_time = min(backoff, settings.const.MAX_BACKOFF_SECONDS)
            logger.info(f"⏳ Waiting {wait_time}s before retry...")
            time.sleep(wait_time)
            backoff = min(backoff * 2, settings.const.MAX_BACKOFF_SECONDS)


def init_migration_table(cursor):
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version VARCHAR(255) PRIMARY KEY,
            filename VARCHAR(255) NOT NULL,
            checksum VARCHAR(64) NOT NULL,
            status VARCHAR(20) NOT NULL,
            executed_at TIMESTAMP,
            execution_time_ms INTEGER,
            error_message TEXT,
            created_at TIMESTAMP
        )
    """)


def get_migration_status(cursor, version):
    """特定バージョンのマイグレーションステータスを取得"""
    cursor.execute(
        """
        SELECT status, checksum, filename
        FROM schema_migrations
        WHERE version = %s
        ORDER BY executed_at DESC
        LIMIT 1
        """,
        (version,),
    )
    row = cursor.fetchone()
    if row:
        return {"status": row[0], "checksum": row[1], "filename": row[2]}
    return None


def calculate_checksum(file_path):
    sha256_hash = hashlib.sha256()
    with Path(file_path).open("rb") as f:
        for byte_block in iter(lambda: f.read(settings.const.CHUNK_SIZE), b""):
            sha256_hash.update(byte_block)
    return sha256_hash.hexdigest()


def get_migration_files():
    migrations_dir = Path(__file__).parent / "migrations"

    if not migrations_dir.exists():
        return []

    sql_files = sorted(migrations_dir.glob("*.sql"))
    return [
        {
            "version": sql_file.stem.split("_")[0],
            "filename": sql_file.name,
            "path": sql_file,
        }
        for sql_file in sql_files
    ]


def get_timestamp():
    return datetime.now(UTC).strftime(settings.const.TIMESTAMP_FORMAT)


def calculate_execution_time_ms(start_time):
    return int((time.time() - start_time) * 1000)


def record_migration_result(
    conn,
    cursor,
    migration,
    checksum,
    status,
    executed_at,
    execution_time_ms,
    error_message=None,
):
    try:
        cursor.execute(
            """
            INSERT INTO schema_migrations
            (version, filename, checksum, status, executed_at, execution_time_ms, error_message, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (version) DO UPDATE SET
                filename = EXCLUDED.filename,
                checksum = EXCLUDED.checksum,
                status = EXCLUDED.status,
                executed_at = EXCLUDED.executed_at,
                execution_time_ms = EXCLUDED.execution_time_ms,
                error_message = EXCLUDED.error_message,
                created_at = EXCLUDED.created_at
            """,
            (
                migration["version"],
                migration["filename"],
                checksum,
                status,
                executed_at,
                execution_time_ms,
                error_message,
                get_timestamp(),
            ),
        )
        conn.commit()
        logger.info(f"  ✓ Recorded migration status: {status}")
    except Exception as e:
        conn.rollback()
        masked_error = mask_sensitive_info(str(e))
        logger.warning(f"  ⚠️ Failed to record migration result: {masked_error}")
        raise


def apply_migration(conn, cursor, migration):
    checksum = calculate_checksum(migration["path"])
    start_time = time.time()
    executed_at = get_timestamp()

    try:
        with migration["path"].open() as f:
            sql_content = f.read()

        # DSQL制約: トランザクション内で複数DDL文を実行できない
        # SQLをステートメントごとに分割して個別に実行
        statements = []
        for stmt in sql_content.split(";"):
            # 各ステートメント内の行コメントを削除
            lines = [
                line for line in stmt.split("\n")
                if line.strip() and not line.strip().startswith("--")
            ]
            clean_stmt = "\n".join(lines).strip()
            if clean_stmt:
                statements.append(clean_stmt)

        for i, statement in enumerate(statements, 1):
            # SQL文の最初の単語を抽出（CREATE TABLE, CREATE INDEX等）
            first_words = " ".join(statement.split()[:3])
            logger.info(f"  [{i}/{len(statements)}] Executing: {first_words}...")
            cursor.execute(statement)
            conn.commit()  # DDL文ごとにコミット

        logger.info(f"  📝 Recording migration result...")
        execution_time_ms = calculate_execution_time_ms(start_time)
        record_migration_result(
            conn,
            cursor,
            migration,
            checksum,
            settings.const.MIGRATION_STATUS_SUCCESS,
            executed_at,
            execution_time_ms,
        )
        logger.info(f"  ✅ Record complete")

    except Exception as e:
        conn.rollback()
        execution_time_ms = calculate_execution_time_ms(start_time)
        error_message = str(e)
        masked_error = mask_sensitive_info(error_message)

        # テーブル/インデックスが既に存在する場合、実際には成功している
        if "already exists" in error_message.lower():
            logger.info(f"  ℹ️  Migration objects already exist, treating as success")
            record_migration_result(
                conn,
                cursor,
                migration,
                checksum,
                settings.const.MIGRATION_STATUS_SUCCESS,
                executed_at,
                execution_time_ms,
            )
            logger.info(f"  ✅ Record complete")
            return

        # その他のエラーは失敗として記録（マスクした情報を保存）
        record_migration_result(
            conn,
            cursor,
            migration,
            checksum,
            settings.const.MIGRATION_STATUS_FAILED,
            executed_at,
            execution_time_ms,
            masked_error,
        )
        raise Exception(f"Migration failed: {masked_error}") from e


def should_apply_migration(cursor, migration):
    """
    マイグレーションを実行すべきか判定（業界標準のロジック）

    Returns:
        tuple: (should_apply: bool, reason: str)
    """
    version = migration["version"]
    current_checksum = calculate_checksum(migration["path"])
    status = get_migration_status(cursor, version)

    if status is None:
        # 未実行 → 実行する
        return (True, f"New migration: {migration['filename']}")

    if status["status"] == settings.const.MIGRATION_STATUS_SUCCESS:
        # 成功済み
        if status["checksum"] == current_checksum:
            # チェックサム一致 → スキップ
            return (False, f"Already applied: {migration['filename']}")
        else:
            # チェックサム不一致 → エラー（forward-only原則）
            raise Exception(
                f"Migration {migration['filename']} has been modified after being applied. "
                f"This violates forward-only migration principle. "
                f"Create a new migration instead of modifying existing ones."
            )

    elif status["status"] == settings.const.MIGRATION_STATUS_FAILED:
        # 失敗済み → 再実行を許可
        if status["checksum"] == current_checksum:
            return (True, f"Retrying failed migration: {migration['filename']}")
        else:
            # ファイルが修正されている → 失敗レコードを削除して再実行
            cursor.execute(
                "DELETE FROM schema_migrations WHERE version = %s AND status = %s",
                (version, settings.const.MIGRATION_STATUS_FAILED)
            )
            return (True, f"Retrying modified failed migration: {migration['filename']}")

    return (False, f"Unknown status: {status['status']}")


def run_migrations(allow_skip_if_not_ready=True):
    if not wait_for_dsql_ready(allow_skip=allow_skip_if_not_ready):
        return {
            "success": True,
            "skipped": True,
            "message": "Migration skipped: DSQL cluster not ready yet.",
        }

    with closing(get_dsql_connection()) as conn, closing(conn.cursor()) as cursor:
        init_migration_table(cursor)
        conn.commit()

        migrations = get_migration_files()
        applied_count = 0
        skipped_count = 0

        for migration in migrations:
            should_apply, reason = should_apply_migration(cursor, migration)

            if should_apply:
                logger.info(f"▶️  {reason}")
                try:
                    apply_migration(conn, cursor, migration)
                    logger.info(f"✅ Successfully applied: {migration['filename']}")
                    applied_count += 1
                except Exception as e:
                    logger.error(f"❌ Failed to apply: {migration['filename']}")
                    raise
            else:
                logger.info(f"⏭️  {reason}")
                skipped_count += 1

        return {
            "success": True,
            "applied_count": applied_count,
            "skipped_count": skipped_count,
            "total_migrations": len(migrations),
            "message": f"Applied {applied_count}, skipped {skipped_count} migration(s)",
        }


@helper.create
def create(event, context):
    """初回デプロイ: EventBridge Schedulerで遅延実行"""
    schedule_info = create_delayed_migration_schedule(delay_minutes=settings.const.INITIAL_MIGRATION_DELAY_MINUTES)
    return {
        "success": True,
        "scheduled": True,
        "message": f"Migration scheduled in {settings.const.INITIAL_MIGRATION_DELAY_MINUTES} minutes.",
        **schedule_info,
    }


@helper.update
def update(event, context):
    """Update: migration実行（失敗したものは自動的に再試行）"""
    try:
        return run_migrations(allow_skip_if_not_ready=False)
    except Exception as e:
        # Fail-safeモード: マイグレーション失敗時もCloudFormation成功
        if settings.env.MIGRATION_FAIL_SAFE:
            masked_error = mask_sensitive_info(str(e))
            logger.warning(f"⚠️ Migration failed but continuing (fail-safe mode): {masked_error}")
            return {
                "success": False,
                "error": masked_error,
                "message": "Migration failed but CloudFormation deployment continues. Check logs and retry manually.",
            }
        raise


@helper.delete
def delete(event, context):
    """Delete: 何もしない（スケジュールは自動削除される）"""
    logger.info("Delete handler called")
    result = {"message": "No action required. Schedule auto-deletes after execution."}
    logger.info(f"Delete handler returning: {result}")
    return result


def lambda_handler(event, context):
    if "RequestType" in event:
        helper(event, context)
    elif event.get("source") == "eventbridge-scheduler" and event.get("action") == "migrate":
        logger.info("EventBridge Scheduler: Executing scheduled migration")
        try:
            return run_migrations(allow_skip_if_not_ready=False)
        except Exception as e:
            if settings.env.MIGRATION_FAIL_SAFE:
                masked_error = mask_sensitive_info(str(e))
                logger.warning(f"⚠️ Migration failed (fail-safe mode): {masked_error}")
                return {"success": False, "error": masked_error}
            raise
    else:
        logger.info("Manual invocation: Executing migration")
        return run_migrations(allow_skip_if_not_ready=False)
