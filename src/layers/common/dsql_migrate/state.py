"""適用の記録（schema_migrations テーブル）

列は以前の実装と同じものに、再開のための statements_applied（そのファイルの何文目まで流したか）を足した。
status は success / failed / in_progress（流している途中。落ちたときはこのまま残る）。
"""

import logging
from dataclasses import dataclass

from dsql.utils import get_timestamp
from dsql_migrate.db import fetch_bool, run_in_transaction
from dsql_migrate.files import Migration

logger = logging.getLogger(__name__)

TABLE = "schema_migrations"

STATUS_SUCCESS = "success"
STATUS_FAILED = "failed"
STATUS_IN_PROGRESS = "in_progress"

TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S"

_CREATE_TABLE = """
    CREATE TABLE IF NOT EXISTS schema_migrations (
        version VARCHAR(255) PRIMARY KEY,
        filename VARCHAR(255) NOT NULL,
        checksum VARCHAR(64) NOT NULL,
        status VARCHAR(20) NOT NULL,
        executed_at TIMESTAMP,
        execution_time_ms INTEGER,
        error_message TEXT,
        created_at TIMESTAMP,
        statements_applied INTEGER
    )
"""

# DSQL の ADD COLUMN は DEFAULT や NOT NULL を付けられないので、NULL のまま足して 0 とみなす
_ADD_STATEMENTS_APPLIED = "ALTER TABLE schema_migrations ADD COLUMN statements_applied INTEGER"

_TABLE_EXISTS = """
    SELECT EXISTS (
        SELECT 1 FROM information_schema.tables
        WHERE table_schema = current_schema() AND table_name = %s
    )
"""
_COLUMN_EXISTS = """
    SELECT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = current_schema() AND table_name = %s AND column_name = %s
    )
"""


@dataclass(frozen=True)
class Record:
    version: str
    filename: str
    checksum: str
    status: str
    statements_applied: int
    executed_at: object = None
    error_message: str | None = None


def ensure_table(conn) -> None:
    """記録のテーブルを用意し、以前の形のテーブルなら statements_applied を足す

    読み出しと DDL は別々のトランザクションにする（DSQL は DDL を DML と同じトランザクションに入れられない）。
    """
    if not run_in_transaction(conn, lambda cur: fetch_bool(cur, _TABLE_EXISTS, (TABLE,))):
        logger.info("%s を作ります", TABLE)
        run_in_transaction(conn, lambda cur: cur.execute(_CREATE_TABLE))
    if not run_in_transaction(conn, lambda cur: fetch_bool(cur, _COLUMN_EXISTS, (TABLE, "statements_applied"))):
        logger.info("%s に statements_applied を足します（以前の形からの移行）", TABLE)
        run_in_transaction(conn, lambda cur: cur.execute(_ADD_STATEMENTS_APPLIED))


def read_records(cursor) -> dict[str, Record]:
    """記録を読む。テーブルや列がまだなくても（status や --dry-run で）読めるようにし、DDL は流さない"""
    if not fetch_bool(cursor, _TABLE_EXISTS, (TABLE,)):
        return {}
    has_progress = fetch_bool(cursor, _COLUMN_EXISTS, (TABLE, "statements_applied"))
    progress = "statements_applied" if has_progress else "NULL"
    cursor.execute(
        "SELECT version, filename, checksum, status, "  # 列名は上の 2 通りの固定値
        f"{progress}, executed_at, error_message FROM schema_migrations"
    )
    return {
        row[0]: Record(
            version=row[0],
            filename=row[1],
            checksum=row[2],
            status=row[3],
            statements_applied=row[4] or 0,
            executed_at=row[5],
            error_message=row[6],
        )
        for row in cursor.fetchall()
    }


def mark_started(cursor, migration: Migration, statements_applied: int) -> None:
    """適用を始めたことを記録する（記録がなければ作り、あれば上書きする。消すことはしない）"""
    now = get_timestamp(TIMESTAMP_FORMAT)
    cursor.execute(
        """
        INSERT INTO schema_migrations
            (version, filename, checksum, status, executed_at, execution_time_ms, error_message, created_at,
             statements_applied)
        VALUES (%s, %s, %s, %s, %s, NULL, NULL, %s, %s)
        ON CONFLICT (version) DO UPDATE SET
            filename = EXCLUDED.filename,
            checksum = EXCLUDED.checksum,
            status = EXCLUDED.status,
            executed_at = EXCLUDED.executed_at,
            execution_time_ms = NULL,
            error_message = NULL,
            statements_applied = EXCLUDED.statements_applied
        """,
        (
            migration.version,
            migration.filename,
            migration.checksum,
            STATUS_IN_PROGRESS,
            now,
            now,
            statements_applied,
        ),
    )


def mark_progress(cursor, version: str, statements_applied: int) -> None:
    cursor.execute(
        "UPDATE schema_migrations SET statements_applied = %s WHERE version = %s",
        (statements_applied, version),
    )


def mark_succeeded(cursor, version: str, execution_time_ms: int) -> None:
    cursor.execute(
        "UPDATE schema_migrations SET status = %s, execution_time_ms = %s, error_message = NULL WHERE version = %s",
        (STATUS_SUCCESS, execution_time_ms, version),
    )


def mark_failed(cursor, version: str, execution_time_ms: int, error_message: str) -> None:
    """失敗を記録する（error_message は機密情報を伏せたもの。statements_applied はそのまま残す）"""
    cursor.execute(
        "UPDATE schema_migrations SET status = %s, execution_time_ms = %s, error_message = %s WHERE version = %s",
        (STATUS_FAILED, execution_time_ms, error_message, version),
    )
