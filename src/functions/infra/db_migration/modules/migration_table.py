def init_migration_table(cursor):
    """マイグレーション管理テーブルを初期化"""
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version VARCHAR(255) PRIMARY KEY,
            filename VARCHAR(255) NOT NULL,
            checksum VARCHAR(64) NOT NULL,
            status VARCHAR(20) NOT NULL,
            executed_at TIMESTAMP,
            execution_time_ms INTEGER,
            error_message TEXT,
            created_at TIMESTAMP
        )
    """)


def get_migration_status(cursor, version):
    """特定バージョンのマイグレーションステータスを取得"""
    cursor.execute(
        """
        SELECT status, checksum, filename
        FROM schema_migrations
        WHERE version = %s
        ORDER BY executed_at DESC
        LIMIT 1
        """,
        (version,),
    )
    row = cursor.fetchone()
    if row:
        return {"status": row[0], "checksum": row[1], "filename": row[2]}
    return None
