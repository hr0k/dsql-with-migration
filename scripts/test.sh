#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

if [ "${1:-}" = "-h" ] || [ "${1:-}" = "--help" ]; then
    echo "Usage: ./scripts/test.sh [pytest の引数...]"
    echo "カバレッジ付きでテストを実行する (先に ./scripts/setup.sh が必要)"
    exit 0
fi

# mise と同じく .env があれば読み込む
if [ -f .env ]; then
    set -a
    # shellcheck source=/dev/null
    . ./.env
    set +a
fi

# mise.toml の PYTHONPATH と同じ設定
export PYTHONPATH="$PWD/src:$PWD/src/layers/common"

if [ ! -x .venv/bin/pytest ]; then
    echo "❌ .venv/bin/pytest not found. Run: ./scripts/setup.sh"
    exit 1
fi

echo "🧪 Running tests with coverage..."
.venv/bin/pytest --cov=src --cov-report=html --cov-report=term "$@"
echo ""
echo "Coverage report: htmlcov/index.html"
