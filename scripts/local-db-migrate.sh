#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

if [ "${1:-}" = "-h" ] || [ "${1:-}" = "--help" ]; then
    echo "Usage: ./scripts/local-db-migrate.sh <file>"
    echo "ローカル PostgreSQL で指定のマイグレーションを実行する"
    exit 0
fi

MIGRATION_FILE=${1:-}

if [ -z "$MIGRATION_FILE" ]; then
    echo "❌ Migration file required"
    echo "Usage: ./scripts/local-db-migrate.sh <file>"
    echo "Available: $(find src/functions/infra/db_migration/migrations -maxdepth 1 -name '*.sql' -exec basename {} \; 2>/dev/null | sort | tr '\n' ' ')"
    exit 1
fi

MIGRATION_PATH="src/functions/infra/db_migration/migrations/${MIGRATION_FILE}"
if [ ! -f "$MIGRATION_PATH" ]; then
    echo "❌ Error: Migration file not found: $MIGRATION_PATH"
    exit 1
fi

# shellcheck source=scripts/lib/local-db.sh
. scripts/lib/local-db.sh

echo "🔧 Running migration: $MIGRATION_FILE"
if ! run_local_sql "$MIGRATION_PATH"; then
    echo "❌ Migration failed: $MIGRATION_FILE"
    exit 1
fi
echo "✅ Migration completed"
