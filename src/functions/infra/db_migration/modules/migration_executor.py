import time

from aws_lambda_powertools import Logger

from dsql.utils import calculate_execution_time_ms, get_timestamp, mask_sensitive_info
from modules.file_manager import calculate_checksum
from modules.migration_table import get_migration_status
from settings import const, env

logger = Logger(level=env.LOG_LEVEL)


def record_migration_result(  # noqa: PLR0917  # DB記録用に引数が多い
    conn,
    cursor,
    migration,
    checksum,
    status,
    executed_at,
    execution_time_ms,
    error_message=None,
):
    """マイグレーション結果を記録"""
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
                get_timestamp(const.TIMESTAMP_FORMAT),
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
    """マイグレーションを適用"""
    checksum = calculate_checksum(migration["path"])
    start_time = time.time()
    executed_at = get_timestamp(const.TIMESTAMP_FORMAT)

    try:
        with migration["path"].open() as f:
            sql_content = f.read()

        # DSQLの制約でトランザクション内で複数DDL文を実行できない
        # SQLをステートメントごとに分割して個別に実行する
        statements = []
        for stmt in sql_content.split(";"):
            # 各ステートメント内の行コメントを削除
            lines = [line for line in stmt.split("\n") if line.strip() and not line.strip().startswith("--")]
            clean_stmt = "\n".join(lines).strip()
            if clean_stmt:
                statements.append(clean_stmt)

        for i, statement in enumerate(statements, 1):
            # SQL文の最初の単語を抽出（CREATE TABLE, CREATE INDEX等）
            first_words = " ".join(statement.split()[:5])
            logger.info(f"  [{i}/{len(statements)}] Executing: {first_words}...")
            cursor.execute(statement)
            conn.commit()  # DDL文ごとにコミット

        logger.info("  📝 Recording migration result...")
        execution_time_ms = calculate_execution_time_ms(start_time)
        record_migration_result(
            conn,
            cursor,
            migration,
            checksum,
            const.MIGRATION_STATUS_SUCCESS,
            executed_at,
            execution_time_ms,
        )
        logger.info("  ✅ Record complete")

    except Exception as e:
        conn.rollback()
        execution_time_ms = calculate_execution_time_ms(start_time)
        error_message = str(e)
        masked_error = mask_sensitive_info(error_message)

        # テーブル/インデックスが既に存在する場合、実際には成功している
        if "already exists" in error_message.lower():
            logger.info("  ℹ️  Migration objects already exist, treating as success")
            record_migration_result(
                conn,
                cursor,
                migration,
                checksum,
                const.MIGRATION_STATUS_SUCCESS,
                executed_at,
                execution_time_ms,
            )
            logger.info("  ✅ Record complete")
            return

        # その他のエラーは失敗として記録（マスクした情報を保存）
        record_migration_result(
            conn,
            cursor,
            migration,
            checksum,
            const.MIGRATION_STATUS_FAILED,
            executed_at,
            execution_time_ms,
            masked_error,
        )
        raise Exception(f"Migration failed: {masked_error}") from e


def should_apply_migration(cursor, migration):
    """
    マイグレーションを実行すべきか判定

    Returns:
        tuple: (should_apply: bool, reason: str)
    """
    version = migration["version"]
    current_checksum = calculate_checksum(migration["path"])
    status = get_migration_status(cursor, version)

    if status is None:
        # 未実行を実行する
        return (True, f"New migration: {migration['filename']}")

    if status["status"] == const.MIGRATION_STATUS_SUCCESS:
        # 成功済み
        if status["checksum"] == current_checksum:
            # チェックサムが一致するものはスキップ
            return (False, f"Already applied: {migration['filename']}")
        # チェックサム不一致な場合エラー（forward-only原則）
        raise Exception(
            f"Migration {migration['filename']} has been modified after being applied. "
            f"This violates forward-only migration principle. "
            f"Create a new migration instead of modifying existing ones."
        )

    if status["status"] == const.MIGRATION_STATUS_FAILED:
        # 失敗済みを再実行する
        if status["checksum"] == current_checksum:
            return (True, f"Retrying failed migration: {migration['filename']}")
        # ファイルが修正されているものは失敗レコードを削除して再実行
        cursor.execute(
            "DELETE FROM schema_migrations WHERE version = %s AND status = %s",
            (version, const.MIGRATION_STATUS_FAILED),
        )
        return (True, f"Retrying modified failed migration: {migration['filename']}")

    return (False, f"Unknown status: {status['status']}")
