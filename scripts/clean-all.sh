#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

if [ "${1:-}" = "-h" ] || [ "${1:-}" = "--help" ]; then
    echo "Usage: ./scripts/clean-all.sh"
    echo "ビルド生成物と .venv を削除する"
    exit 0
fi

./scripts/clean.sh

echo "🧹 Cleaning venv..."
rm -rf .venv/

echo "✅ All clean!"
