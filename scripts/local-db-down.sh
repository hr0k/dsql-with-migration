#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

if [ "${1:-}" = "-h" ] || [ "${1:-}" = "--help" ]; then
    echo "Usage: ./scripts/local-db-down.sh"
    echo "ローカル PostgreSQL を停止する"
    exit 0
fi

echo "🛑 Stopping local PostgreSQL..."
docker compose down
echo "✅ PostgreSQL stopped"
