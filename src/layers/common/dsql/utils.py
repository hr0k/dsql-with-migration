"""DSQL汎用ユーティリティ関数"""

import re
import time
from datetime import UTC, datetime


def mask_sensitive_info(text: str) -> str:
    """ログ出力からトークンなどの機密情報をマスク

    Parameters
    ----------
    text : str
        マスク対象のテキスト

    Returns
    -------
    str
        マスク済みテキスト
    """
    if not isinstance(text, str):
        text = str(text)

    text = re.sub(r"password=[^\s&]+", "password=***", text)
    text = re.sub(r"Action=DbConnect[^\s]+", "Action=DbConnect***", text)
    text = re.sub(r"X-Amz-Signature=[a-f0-9]+", "X-Amz-Signature=***", text)
    text = re.sub(r"X-Amz-Security-Token=[^\s&]+", "X-Amz-Security-Token=***", text)

    return text


def get_timestamp(format_str: str = "%Y-%m-%d %H:%M:%S") -> str:
    """UTC タイムスタンプを取得

    Parameters
    ----------
    format_str : str, default="%Y-%m-%d %H:%M:%S"
        タイムスタンプフォーマット

    Returns
    -------
    str
        フォーマット済みタイムスタンプ
    """
    return datetime.now(UTC).strftime(format_str)


def calculate_execution_time_ms(start_time: float) -> int:
    """実行時間をミリ秒で計算

    Parameters
    ----------
    start_time : float
        time.time()で取得した開始時刻

    Returns
    -------
    int
        実行時間（ミリ秒）
    """
    return int((time.time() - start_time) * 1000)


def chunk_list(items: list, chunk_size: int):
    """リストを指定サイズに分割

    Parameters
    ----------
    items : list
        分割対象のリスト
    chunk_size : int
        1チャンクのサイズ

    Yields
    ------
    list
        分割されたチャンク
    """
    for i in range(0, len(items), chunk_size):
        yield items[i : i + chunk_size]
