import re
import time
from datetime import UTC, datetime

from settings import const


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


def get_timestamp():
    return datetime.now(UTC).strftime(const.TIMESTAMP_FORMAT)


def calculate_execution_time_ms(start_time):
    return int((time.time() - start_time) * 1000)
