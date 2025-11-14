from aws_lambda_powertools import Logger
from crhelper import CfnResource
from modules.orchestrator import run_migrations
from modules.scheduler import create_delayed_migration_schedule
from modules.utils import mask_sensitive_info

from settings import env

logger = Logger(level=env.LOG_LEVEL)
helper = CfnResource()


@helper.create
def create(event, context):
    """初回デプロイ: 遅延設定に応じてスケジュールor即時実行"""
    delay_minutes = env.INITIAL_MIGRATION_DELAY_MINUTES

    if delay_minutes == 0:
        # 即時実行
        logger.info("INITIAL_MIGRATION_DELAY_MINUTES=0, executing migration immediately")
        try:
            return run_migrations(allow_skip_if_not_ready=False)
        except Exception as e:
            # Fail-safeモード: マイグレーション失敗時もCloudFormation成功
            if env.MIGRATION_FAIL_SAFE:
                masked_error = mask_sensitive_info(str(e))
                logger.warning(
                    f"⚠️ Migration failed but continuing (fail-safe mode): {masked_error}"
                )
                return {
                    "success": False,
                    "error": masked_error,
                    "message": "Migration failed but CloudFormation deployment continues. Check logs and retry manually.",
                }
            raise
    else:
        # 遅延実行（既存ロジック）
        logger.info(f"INITIAL_MIGRATION_DELAY_MINUTES={delay_minutes}, scheduling migration")
        schedule_info = create_delayed_migration_schedule(context, delay_minutes=delay_minutes)
        return {
            "success": True,
            "scheduled": True,
            "message": f"Migration scheduled in {delay_minutes} minutes.",
            **schedule_info,
        }


@helper.update
def update(event, context):
    """Update: migration実行（失敗したものは自動的に再試行）"""
    try:
        return run_migrations(allow_skip_if_not_ready=False)
    except Exception as e:
        # Fail-safeモード: マイグレーション失敗時もCloudFormation成功
        if env.MIGRATION_FAIL_SAFE:
            masked_error = mask_sensitive_info(str(e))
            logger.warning(f"⚠️ Migration failed but continuing (fail-safe mode): {masked_error}")
            return {
                "success": False,
                "error": masked_error,
                "message": "Migration failed but CloudFormation deployment continues. Check logs and retry manually.",
            }
        raise


@helper.delete
def delete(event, context):
    """Delete: 何もしない（スケジュールは自動削除される）"""
    logger.info("Delete handler called")
    result = {"message": "No action required. Schedule auto-deletes after execution."}
    logger.info(f"Delete handler returning: {result}")
    return result
