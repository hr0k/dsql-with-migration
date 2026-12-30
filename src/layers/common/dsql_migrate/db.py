"""接続と、1 トランザクションごとの実行（OCC のやり直しつき）"""

import logging
import time
from collections.abc import Callable
from typing import Any

from aurora_dsql_psycopg import is_occ_error

from dsql.dsql_client import get_dsql_connection
from dsql.utils import mask_sensitive_info

logger = logging.getLogger(__name__)

# OCC 競合（40001 / OC000 / OC001）のやり直し
OCC_ATTEMPTS = 5
OCC_INITIAL_BACKOFF_SECONDS = 0.2
OCC_MAX_BACKOFF_SECONDS = 3.0

# 接続のやり直し（作ったばかりのクラスタはすぐにつながらないことがある）
CONNECT_ATTEMPTS = 5
CONNECT_INITIAL_BACKOFF_SECONDS = 0.25
CONNECT_MAX_BACKOFF_SECONDS = 3.0


def connect(endpoint: str | None = None, region: str | None = None, attempts: int = CONNECT_ATTEMPTS):
    """公式コネクタで接続する（引数がなければ環境変数 DSQL_CLUSTER_ENDPOINT / AWS_REGION）。失敗したらやり直す"""
    backoff = CONNECT_INITIAL_BACKOFF_SECONDS
    for attempt in range(1, attempts + 1):
        try:
            return get_dsql_connection(endpoint=endpoint, region=region)
        except Exception as e:
            message = f"{type(e).__name__}: {mask_sensitive_info(str(e))}"
            if attempt == attempts:
                raise ConnectionError(f"DSQL に接続できません（{attempts} 回）: {message}") from None
            logger.warning(
                "接続に失敗しました（%d/%d）。%.2f 秒後にやり直します: %s", attempt, attempts, backoff, message
            )
            time.sleep(backoff)
            backoff = min(backoff * 2, CONNECT_MAX_BACKOFF_SECONDS)
    raise AssertionError("unreachable")  # pragma: no cover


def _rollback_quietly(conn) -> None:
    try:
        conn.rollback()
    except Exception as e:  # 接続が切れているときなど。元の例外を優先する
        logger.warning("ロールバックに失敗しました: %s", mask_sensitive_info(str(e)))


def run_in_transaction(conn, fn: Callable[[Any], Any], attempts: int = OCC_ATTEMPTS) -> Any:
    """fn(cursor) を 1 つのトランザクションで実行してコミットし、fn の戻り値を返す

    DSQL は DDL と DML を同じトランザクションに混ぜられず、DDL も 1 トランザクションに 1 つだけなので、
    呼び出し側は 1 回の呼び出しに DDL 1 つ、または DML（と読み出し）だけを入れる。
    OCC 競合はロールバックしてやり直す。それ以外の例外はロールバックしてそのまま出す。
    """
    backoff = OCC_INITIAL_BACKOFF_SECONDS
    for attempt in range(1, attempts + 1):
        try:
            with conn.cursor() as cursor:
                result = fn(cursor)
            conn.commit()
            return result
        except Exception as e:
            _rollback_quietly(conn)
            if not is_occ_error(e) or attempt == attempts:
                raise
            logger.warning("OCC 競合のためやり直します（%d/%d）: %s", attempt, attempts, mask_sensitive_info(str(e)))
            time.sleep(backoff)
            backoff = min(backoff * 2, OCC_MAX_BACKOFF_SECONDS)
    raise AssertionError("unreachable")  # pragma: no cover


def fetch_bool(cursor, sql: str, params: tuple = ()) -> bool:
    cursor.execute(sql, params)
    row = cursor.fetchone()
    return bool(row and row[0])
