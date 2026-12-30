"""同時実行を防ぐロック（DSQL には advisory lock がないため、1 行のロック用テーブルで行う）

ロックは id = 1 の 1 行で、持ち主（owner）と期限（expires_at）を持つ。
- 取る: 行がなければ作り、期限切れか自分のものなら上書きする。読み出しと書き込みは 1 トランザクションで行い、
  同時に取ろうとした相手とは OCC でぶつかる（やり直すと相手の行が見えるので「ほかの実行が持っている」になる）
- 延ばす: 文を 1 つ流すたび・ジョブを待つたびに期限を延ばす。自分の行でなくなっていたら止める
- 放す: 最後に（失敗しても）自分の行を消す
時刻は DB の now() を使い、実行する機械の時計のずれに左右されないようにする。
"""

import logging
import os
import uuid
from collections.abc import Iterator
from contextlib import contextmanager

import psycopg

from dsql.utils import mask_sensitive_info
from dsql_migrate.db import run_in_transaction
from dsql_migrate.errors import LockError

logger = logging.getLogger(__name__)

LOCK_TTL_SECONDS = 600

_CREATE_TABLE = """
    CREATE TABLE IF NOT EXISTS schema_migrations_lock (
        id INTEGER PRIMARY KEY,
        owner VARCHAR(255) NOT NULL,
        acquired_at TIMESTAMPTZ NOT NULL,
        expires_at TIMESTAMPTZ NOT NULL
    )
"""
_LOCK_ID = 1


def default_owner() -> str:
    """ロックの持ち主の名前（どこから流したかがわかる程度。ホスト名などは入れない）"""
    if run_id := os.environ.get("GITHUB_RUN_ID"):
        where = f"actions-{run_id}"
    elif os.environ.get("AWS_LAMBDA_FUNCTION_NAME"):
        where = "lambda"
    else:
        where = "local"
    return f"{where}-{os.getpid()}-{uuid.uuid4().hex[:8]}"


def ensure_table(conn) -> None:
    run_in_transaction(conn, lambda cur: cur.execute(_CREATE_TABLE))


def _acquire(cursor, owner: str, ttl_seconds: int) -> None:
    cursor.execute("SELECT owner, expires_at < now() FROM schema_migrations_lock WHERE id = %s", (_LOCK_ID,))
    row = cursor.fetchone()
    if row is None:
        cursor.execute(
            "INSERT INTO schema_migrations_lock (id, owner, acquired_at, expires_at) "
            "VALUES (%s, %s, now(), now() + %s * INTERVAL '1 second')",
            (_LOCK_ID, owner, ttl_seconds),
        )
        return
    holder, expired = row
    if holder != owner and not expired:
        raise LockError(f"ほかの実行（{holder}）がマイグレーション中です。終わってから流し直してください")
    if holder != owner:
        logger.warning("期限切れのロック（%s）を引き継ぎます。前の実行は途中で止まった可能性があります", holder)
    cursor.execute(
        "UPDATE schema_migrations_lock SET owner = %s, acquired_at = now(), "
        "expires_at = now() + %s * INTERVAL '1 second' WHERE id = %s",
        (owner, ttl_seconds, _LOCK_ID),
    )


def _refresh(cursor, owner: str, ttl_seconds: int) -> None:
    cursor.execute(
        "UPDATE schema_migrations_lock SET expires_at = now() + %s * INTERVAL '1 second' WHERE id = %s AND owner = %s",
        (ttl_seconds, _LOCK_ID, owner),
    )
    if cursor.rowcount != 1:
        raise LockError("ロックを失いました（期限が切れてほかの実行に引き継がれた可能性があります）。止めます")


def _release(cursor, owner: str) -> None:
    cursor.execute("DELETE FROM schema_migrations_lock WHERE id = %s AND owner = %s", (_LOCK_ID, owner))


class MigrationLock:
    def __init__(self, conn, owner: str, ttl_seconds: int):
        self.conn = conn
        self.owner = owner
        self.ttl_seconds = ttl_seconds

    def refresh(self) -> None:
        run_in_transaction(self.conn, lambda cur: _refresh(cur, self.owner, self.ttl_seconds))


@contextmanager
def migration_lock(conn, owner: str | None = None, ttl_seconds: int = LOCK_TTL_SECONDS) -> Iterator[MigrationLock]:
    """ロックを取り、抜けるときに（失敗しても）放す"""
    owner = owner or default_owner()
    ensure_table(conn)
    try:
        run_in_transaction(conn, lambda cur: _acquire(cur, owner, ttl_seconds))
    except psycopg.errors.UniqueViolation:
        # 同時に行を作ろうとした相手が先にコミットした
        raise LockError("ほかの実行がマイグレーションを始めました。終わってから流し直してください") from None
    logger.info("ロックを取りました（%s）", owner)
    try:
        yield MigrationLock(conn, owner, ttl_seconds)
    finally:
        try:
            run_in_transaction(conn, lambda cur: _release(cur, owner))
            logger.info("ロックを放しました")
        except Exception as e:
            # 放せなくても期限が切れれば次の実行が引き継げる。元の例外を優先する
            logger.warning("ロックを放せませんでした（期限切れで引き継がれます）: %s", mask_sensitive_info(str(e)))
