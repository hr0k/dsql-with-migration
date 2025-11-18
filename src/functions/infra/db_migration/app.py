from aws_lambda_powertools import Logger
from handlers.cfn_handlers import helper
from modules.orchestrator import run_migrations

from settings import env

logger = Logger(level=env.LOG_LEVEL)


def lambda_handler(event, context):
    if "RequestType" in event:
        # CloudFormation Custom Resource
        helper(event, context)
    else:
        # Manual invocation
        logger.info("Manual invocation: Executing migration")
        return run_migrations()
