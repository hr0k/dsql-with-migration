"""Aurora DSQL Client Module"""

import re
from contextlib import closing

import boto3
import psycopg
from aws_lambda_powertools import Logger
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from dsql.settings import const, env

logger = Logger(service="dsql_client")


def log_retry_attempt(retry_state):
    """リトライ時のログ記録

    Parameters
    ----------
    retry_state : tenacity.RetryCallState
        リトライの状態情報
    """
    logger.warning(
        "Retrying due to error",
        extra={
            "extra_data": {
                "attempt_number": retry_state.attempt_number,
                "outcome": str(retry_state.outcome.exception()) if retry_state.outcome else None,
            }
        },
    )


def mask_token_in_error(error_message: str) -> str:
    """エラーメッセージの情報をマスク

    Parameters
    ----------
    error_message : str
        エラーメッセージ

    Returns
    -------
    str
        マスク済みエラーメッセージ
    """
    # パスワードパラメータを含むパターンをマスク
    masked = re.sub(r"password=[^\s&]+", "password=***", error_message)
    # クエリパラメータ形式のトークンをマスク
    return re.sub(r"Action=DbConnect[^\s]+", "Action=DbConnect***", masked)


def get_dsql_connection():
    """Aurora DSQL接続を取得（IAM認証）"""
    endpoint = env.DSQL_CLUSTER_ENDPOINT
    host = endpoint.split(":")[0] if ":" in endpoint else endpoint

    client = boto3.client("dsql", region_name=env.AWS_REGION)
    password_token = client.generate_db_connect_admin_auth_token(
        Hostname=host,
        Region=env.AWS_REGION,
        ExpiresIn=const.DB_TOKEN_EXPIRY_SECONDS,
    )

    try:
        return psycopg.connect(
            host=host,
            dbname=const.DB_NAME,
            user=const.DB_USER,
            password=password_token,
            sslmode=const.DB_SSL_MODE,
            autocommit=False,
        )
    except Exception as e:
        # トークンをマスクして再raise
        masked_error = mask_token_in_error(str(e))
        raise type(e)(masked_error) from None


@retry(
    stop=stop_after_attempt(const.QUERY_RETRY_ATTEMPTS),
    wait=wait_exponential(
        multiplier=const.QUERY_RETRY_MULTIPLIER,
        min=const.QUERY_RETRY_MIN_WAIT,
        max=const.QUERY_RETRY_MAX_WAIT,
    ),
    retry=retry_if_exception_type(psycopg.OperationalError),
    before_sleep=log_retry_attempt,
    reraise=True,
)
def execute_query(query, params=None, fetch_results=True):
    """DSQLに対してクエリを実行する関数

    Parameters
    ----------
    query : str
        実行するSQLクエリ
    params : tuple | dict, optional
        クエリパラメータ
    fetch_results : bool, default=True
        結果を取得するかどうか（SELECTの場合True、INSERT/UPDATE/DELETEの場合False）

    Returns
    -------
    list | None
        fetch_results=Trueの場合は結果セット、Falseの場合はNone

    Raises
    ------
    psycopg.OperationalError
        一時的なエラー（リトライ後も失敗した場合）
    psycopg.IntegrityError
        データ整合性エラー（即座に失敗）
    psycopg.ProgrammingError
        SQL構文エラー（即座に失敗）

    Notes
    -----
    - psycopg.OperationalErrorの場合、自動的にリトライします（最大3回、Exponential Backoff）
    - IntegrityErrorやProgrammingErrorなど、リトライしても解決しないエラーは即座に失敗します
    - DSQLはトランザクションをサポートしていないため、一時的なエラーでのリトライが重要です
    """
    with closing(get_dsql_connection()) as conn:
        try:
            with closing(conn.cursor()) as cursor:
                cursor.execute(query, params) if params else cursor.execute(query)

                if fetch_results:
                    return cursor.fetchall()

                conn.commit()
                return None
        except psycopg.OperationalError:
            # リトライ可能なエラー（接続エラー、一時的なエラー等）
            conn.rollback()
            logger.warning(
                "OperationalError occurred, will retry if attempts remain",
                extra={"extra_data": {"query": query[:100]}},
            )
            raise
        except (psycopg.IntegrityError, psycopg.ProgrammingError) as e:
            # リトライ不可能なエラー（データ整合性エラー、SQL構文エラー等）
            conn.rollback()
            logger.error(
                f"Non-retryable error occurred: {type(e).__name__}",
                extra={
                    "extra_data": {
                        "query": query[:100],
                        "error": str(e)[:200],
                        "error_type": type(e).__name__,
                    }
                },
            )
            raise
        except Exception:
            # その他の予期しないエラー
            conn.rollback()
            raise
