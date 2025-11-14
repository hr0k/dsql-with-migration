from contextlib import closing

from aws_lambda_powertools import Logger

from dsql.dsql_client import get_dsql_connection
from modules.connection import wait_for_dsql_ready
from modules.file_manager import get_migration_files
from modules.migration_executor import apply_migration, should_apply_migration
from modules.migration_table import init_migration_table
from settings import env

logger = Logger(level=env.LOG_LEVEL)


def run_migrations(allow_skip_if_not_ready=True):
    if not wait_for_dsql_ready(allow_skip=allow_skip_if_not_ready):
        return {
            "success": True,
            "skipped": True,
            "message": "Migration skipped: DSQL cluster not ready yet.",
        }

    with closing(get_dsql_connection()) as conn, closing(conn.cursor()) as cursor:
        init_migration_table(cursor)
        conn.commit()

        migrations = get_migration_files()
        applied_count = 0
        skipped_count = 0

        for migration in migrations:
            should_apply, reason = should_apply_migration(cursor, migration)

            if should_apply:
                logger.info(f"▶️  {reason}")
                try:
                    apply_migration(conn, cursor, migration)
                    logger.info(f"✅ Successfully applied: {migration['filename']}")
                    applied_count += 1
                except Exception:
                    logger.error(f"❌ Failed to apply: {migration['filename']}")
                    raise
            else:
                logger.info(f"⏭️  {reason}")
                skipped_count += 1

        return {
            "success": True,
            "applied_count": applied_count,
            "skipped_count": skipped_count,
            "total_migrations": len(migrations),
            "message": f"Applied {applied_count}, skipped {skipped_count} migration(s)",
        }
