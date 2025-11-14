from aws_lambda_powertools import Logger
from handlers.cfn_handlers import helper
from modules.orchestrator import run_migrations
from modules.utils import mask_sensitive_info

from settings import env

logger = Logger(level=env.LOG_LEVEL)


def lambda_handler(event, context):
    if "RequestType" in event:
        helper(event, context)
    elif event.get("source") == "eventbridge-scheduler" and event.get("action") == "migrate":
        logger.info("EventBridge Scheduler: Executing scheduled migration")
        try:
            return run_migrations(allow_skip_if_not_ready=False)
        except Exception as e:
            if env.MIGRATION_FAIL_SAFE:
                masked_error = mask_sensitive_info(str(e))
                logger.warning(f"⚠️ Migration failed (fail-safe mode): {masked_error}")
                return {"success": False, "error": masked_error}
            raise
    else:
        logger.info("Manual invocation: Executing migration")
        return run_migrations(allow_skip_if_not_ready=False)
