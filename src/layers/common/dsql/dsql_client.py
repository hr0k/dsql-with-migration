"""Aurora DSQL Client Module

接続には公式の Aurora DSQL Connector for Python（aurora_dsql_psycopg）を使う。
IAM 認証トークンは接続ごとにコネクタが生成するため、自前でのトークン生成は行わない。
コネクタの OCC リトライは接続プール経由のときだけで、connect() 単体ではリトライしないため、tenacity で行う。
"""

import aurora_dsql_psycopg as dsql_connector
import psycopg
from aws_lambda_powertools import Logger
from tenacity import (
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

from dsql.settings import const, env
from dsql.utils import mask_sensitive_info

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


def is_retryable_error(error: BaseException) -> bool:
    """リトライ対象のエラーか判定

    psycopg.OperationalError（接続エラー、SQLSTATE 40001 など）に加えて、
    psycopg が既知の例外クラスに対応付けられない DSQL 独自の OCC エラー（OC000 / OC001）も対象にする。

    Parameters
    ----------
    error : BaseException
        発生した例外

    Returns
    -------
    bool
        リトライ対象であれば True
    """
    if isinstance(error, psycopg.OperationalError):
        return True
    return isinstance(error, Exception) and dsql_connector.is_occ_error(error)


def get_dsql_connection(endpoint: str | None = None, region: str | None = None):
    """Aurora DSQL接続を取得（IAM認証）

    IAM 認証トークンは aurora_dsql_psycopg が接続時に生成する（user が admin の場合は admin 用トークン）。

    Parameters
    ----------
    endpoint : str, optional
        接続先のエンドポイント。省略すると環境変数 DSQL_CLUSTER_ENDPOINT
    region : str, optional
        リージョン。省略すると環境変数 AWS_REGION

    Returns
    -------
    psycopg.Connection
        Aurora DSQL への接続
    """
    endpoint = endpoint or env.DSQL_CLUSTER_ENDPOINT
    host = endpoint.split(":")[0] if ":" in endpoint else endpoint

    try:
        return dsql_connector.connect(
            host=host,
            region=region or env.AWS_REGION,
            dbname=const.DB_NAME,
            user=const.DB_USER,
            token_duration_secs=const.DB_TOKEN_EXPIRY_SECONDS,
            sslmode=const.DB_SSL_MODE,
            autocommit=False,
        )
    except psycopg.Error as e:
        # エラーメッセージにトークンが含まれる場合に備えてマスクして再raise
        # （トークン生成時の botocore の例外はトークンを含まないためそのまま送出する）
        raise type(e)(mask_sensitive_info(str(e))) from None


@retry(
    stop=stop_after_attempt(const.QUERY_RETRY_ATTEMPTS),
    wait=wait_exponential(
        multiplier=const.QUERY_RETRY_MULTIPLIER,
        min=const.QUERY_RETRY_MIN_WAIT,
        max=const.QUERY_RETRY_MAX_WAIT,
    ),
    retry=retry_if_exception(is_retryable_error),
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
    psycopg.Error
        OCC 競合エラー（OC000 / OC001。リトライ後も失敗した場合）
    psycopg.IntegrityError
        データ整合性エラー（即座に失敗）
    psycopg.ProgrammingError
        SQL構文エラー（即座に失敗）
    """
    with get_dsql_connection() as conn:
        try:
            with conn.cursor() as cursor:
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
                "Non-retryable error occurred",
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
