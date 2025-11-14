import json
import time
from datetime import UTC, datetime, timedelta

import boto3
from aws_lambda_powertools import Logger
from aws_lambda_powertools.utilities.typing import LambdaContext

from settings import const, env

logger = Logger(level=env.LOG_LEVEL)
scheduler_client = boto3.client("scheduler")


def create_delayed_migration_schedule(context: LambdaContext, delay_minutes: int | None = None):
    """EventBridge Schedulerで遅延実行をスケジュール"""
    if delay_minutes is None:
        delay_minutes = env.INITIAL_MIGRATION_DELAY_MINUTES

    # Lambda contextから情報を取得
    function_arn = context.invoked_function_arn
    scheduler_role_arn = env.SCHEDULER_ROLE_ARN
    schedule_name = f"{env.STACK_NAME}-delayed-migration"

    schedule_time = datetime.now(UTC) + timedelta(minutes=delay_minutes)
    schedule_expression = f"at({schedule_time.strftime('%Y-%m-%dT%H:%M:%S')})"

    logger.info(
        "Creating delayed migration schedule",
        extra={
            "extra_data": {
                "schedule_name": schedule_name,
                "function_arn": function_arn,
                "role_arn": scheduler_role_arn,
                "scheduled_time": schedule_time.isoformat(),
            }
        },
    )

    # IAM eventual consistency対策でリトライ
    for attempt in range(1, const.SCHEDULER_MAX_RETRY_ATTEMPTS + 1):
        try:
            scheduler_client.create_schedule(
                Name=schedule_name,
                ScheduleExpression=schedule_expression,
                FlexibleTimeWindow={"Mode": "OFF"},
                Target={
                    "Arn": function_arn,
                    "RoleArn": scheduler_role_arn,
                    "Input": json.dumps({"source": "eventbridge-scheduler", "action": "migrate"}),
                },
                State="ENABLED",
                ActionAfterCompletion="DELETE",
            )
            logger.info(
                "Successfully created schedule",
                extra={"extra_data": {"schedule_name": schedule_name, "attempt": attempt}},
            )
            return {"schedule_name": schedule_name, "scheduled_time": schedule_time.isoformat()}
        except scheduler_client.exceptions.ConflictException:
            logger.info(
                "Schedule already exists, skipping creation",
                extra={"extra_data": {"schedule_name": schedule_name}},
            )
            return {"schedule_name": schedule_name, "status": "already_exists"}
        except Exception as e:
            error_message = str(e)
            if "execution role" in error_message.lower() and attempt < const.SCHEDULER_MAX_RETRY_ATTEMPTS:
                wait_time = const.SCHEDULER_INITIAL_BACKOFF**attempt
                logger.info(
                    "IAM role not ready, retrying",
                    extra={
                        "extra_data": {
                            "attempt": attempt,
                            "max_retries": const.SCHEDULER_MAX_RETRY_ATTEMPTS,
                            "wait_time_seconds": wait_time,
                        }
                    },
                )
                time.sleep(wait_time)
            else:
                logger.error(
                    "Failed to create schedule after retry attempts",
                    extra={"extra_data": {"attempt": attempt, "error": str(e)}},
                )
                raise
