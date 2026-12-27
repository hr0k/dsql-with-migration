#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

if [ "${1:-}" = "-h" ] || [ "${1:-}" = "--help" ]; then
    echo "Usage: ./scripts/local-db-migrate-all.sh"
    echo "ローカル PostgreSQL で全マイグレーションを順に実行する"
    exit 0
fi

MIGRATION_DIR="src/functions/infra/db_migration/migrations"

# Check if PostgreSQL is running
if ! grep -q "Up" <<< "$(docker compose ps postgres)"; then
    echo "❌ Error: PostgreSQL is not running"
    echo "Run: ./scripts/local-db-up.sh"
    exit 1
fi

echo "🔧 Running all migrations in order..."
echo ""

# Get all .sql files and sort them
MIGRATIONS=$(find "$MIGRATION_DIR" -maxdepth 1 -name '*.sql' 2>/dev/null | sort)

if [ -z "$MIGRATIONS" ]; then
    echo "❌ No migration files found in $MIGRATION_DIR"
    exit 1
fi

# Count total migrations
TOTAL=$(echo "$MIGRATIONS" | wc -l | tr -d ' ')
CURRENT=0

# Run each migration in order
for MIGRATION_PATH in $MIGRATIONS; do
    CURRENT=$((CURRENT + 1))
    MIGRATION_FILE=$(basename "$MIGRATION_PATH")

    echo "[$CURRENT/$TOTAL] Running: $MIGRATION_FILE"

    OUTPUT=$(docker compose exec -T postgres psql -U postgres -d dsql_local -f "/docker-entrypoint-initdb.d/$MIGRATION_FILE" 2>&1)
    if grep -q "ERROR" <<< "$OUTPUT"; then
        echo "❌ Migration failed: $MIGRATION_FILE"
        echo "$OUTPUT"
        exit 1
    fi

    echo "✅ Completed: $MIGRATION_FILE"
    echo ""
done

echo "✅ All $TOTAL migrations completed successfully!"
