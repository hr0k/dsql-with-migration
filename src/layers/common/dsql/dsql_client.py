"""Aurora DSQL Client Module"""

import re
from contextlib import closing

import boto3
import psycopg

from dsql.settings import const, env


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


def execute_query(query, params=None, fetch_results=True):
    """DSQLに対してクエリを実行する関数"""
    with closing(get_dsql_connection()) as conn:
        try:
            with closing(conn.cursor()) as cursor:
                cursor.execute(query, params) if params else cursor.execute(query)

                if fetch_results:
                    return cursor.fetchall()

                conn.commit()
                return None
        except Exception:
            conn.rollback()
            raise
