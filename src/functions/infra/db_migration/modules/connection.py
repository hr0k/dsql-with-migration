import time
from contextlib import closing

from aws_lambda_powertools import Logger

from dsql.dsql_client import get_dsql_connection
from modules.utils import mask_sensitive_info
from settings import const, env

logger = Logger(level=env.LOG_LEVEL)


def wait_for_dsql_ready(max_attempts: int | None = None, allow_skip: bool = False):
    """DSQLクラスターの接続待機（3回までリトライ）"""
    if max_attempts is None:
        max_attempts = const.MAX_RETRY_ATTEMPTS

    backoff = const.INITIAL_BACKOFF_SECONDS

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
                    logger.warning(
                        f"DSQL cluster not ready after {max_attempts} attempts. Skipping migration."
                    )
                    return False
                logger.error(
                    f"All {max_attempts} connection attempts failed. Raising exception for Lambda retry."
                )
                raise RuntimeError(
                    f"DSQL cluster not ready after {max_attempts} attempts. "
                    f"Last error: {error_type}: {error_msg}"
                ) from e

            wait_time = min(backoff, const.MAX_BACKOFF_SECONDS)
            logger.info(f"⏳ Waiting {wait_time}s before retry...")
            time.sleep(wait_time)
            backoff = min(backoff * 2, const.MAX_BACKOFF_SECONDS)
