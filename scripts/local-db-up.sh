#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

if [ "${1:-}" = "-h" ] || [ "${1:-}" = "--help" ]; then
    echo "Usage: ./scripts/local-db-up.sh"
    echo "ローカル PostgreSQL を起動する"
    exit 0
fi

echo "🚀 Starting local PostgreSQL..."
# healthcheck が通るまで待つ
docker compose up -d --wait postgres

echo "✅ PostgreSQL is running on localhost:5432"
echo "   Database: dsql_local"
echo "   User/Password: postgres/postgres"
