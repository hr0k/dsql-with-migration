#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

if [ "${1:-}" = "-h" ] || [ "${1:-}" = "--help" ]; then
    echo "Usage: ./scripts/test.sh [pytest の引数...]"
    echo "カバレッジ付きでテストを実行する (先に ./scripts/setup.sh が必要)"
    exit 0
fi

# mise と同じく .env があれば読み込む（mise から呼ばれたときは mise が読み込み済み）
# shellcheck source=scripts/lib/dotenv.sh
. scripts/lib/dotenv.sh
if [ -z "${MISE_TASK_NAME:-}" ]; then
    # 呼び出し元のシェルの PYTHONPATH は mise と同様に引き継がない（mise から呼ばれたときは mise の値を使う）
    unset PYTHONPATH
fi
load_repo_dotenv

# mise.toml と同じく .env の PYTHONPATH を優先し、無ければ既定値を使う
export PYTHONPATH="${PYTHONPATH:-$PWD/src:$PWD/src/layers/common}"

if [ ! -x .venv/bin/pytest ]; then
    echo "❌ .venv/bin/pytest not found. Run: ./scripts/setup.sh"
    exit 1
fi

echo "🧪 Running tests with coverage..."
.venv/bin/pytest --cov=src --cov-report=html --cov-report=term "$@"
echo ""
echo "Coverage report: htmlcov/index.html"
