from aws_lambda_powertools import Logger
from aws_lambda_powertools.utilities.typing import LambdaContext
from crhelper import CfnResource
from modules.orchestrator import run_migrations

from settings import env

logger = Logger(level=env.LOG_LEVEL)
helper = CfnResource()


@helper.create
def create(event, context: LambdaContext):
    """初回デプロイ: マイグレーションを即時実行"""
    logger.info("Executing migration immediately")
    return run_migrations()


@helper.update
def update(event, context: LambdaContext):
    """Update: migration実行"""
    return run_migrations()


@helper.delete
def delete(event, context):
    """Delete: 何もしない"""
    return {}
