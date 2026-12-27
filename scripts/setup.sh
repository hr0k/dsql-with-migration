#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

if [ "${1:-}" = "-h" ] || [ "${1:-}" = "--help" ]; then
    echo "Usage: ./scripts/setup.sh"
    echo "Python 3.13 の venv (.venv) を作り直して開発依存を入れる"
    exit 0
fi

echo "📦 Setting up development environment..."

# 作り直す .venv の python を拾わないように PATH から外す
PATH="${PATH//"$PWD/.venv/bin:"/}"

# Python 3.13 以上を探す（SETUP_PYTHON で指定も可能）。
# PYTHON は node-gyp などのために設定されていることが多いので使わない
PYTHON=${SETUP_PYTHON:-$(command -v python3.13 || command -v python3 || true)}
if [ -z "$PYTHON" ] || ! "$PYTHON" -c 'import sys; sys.exit(sys.version_info < (3, 13))'; then
    echo "❌ Python 3.13+ required (python3.13 or python3 on PATH, or SETUP_PYTHON). Found: ${PYTHON:-none}"
    exit 1
fi

# venv の python を指していても、venv の外にある元の実行ファイルに置き換える。
# .venv を消したあとに、消した python で venv を作ろうとして失敗しないようにするため
# realpath にはしない（Homebrew や mise のパッチ版の実体に固定され、更新で venv が壊れるため）
PYTHON=$("$PYTHON" -c 'import os, sys; print(os.path.abspath(getattr(sys, "_base_executable", sys.executable)))')
case "$PYTHON" in
    "$PWD/.venv/"*)
        echo "❌ .venv の外にある Python が見つかりません（SETUP_PYTHON で指定してください）"
        exit 1
        ;;
esac
echo "Using Python: $PYTHON"

# venvディレクトリが既にあれば削除
if [ -d ".venv" ]; then
    echo "Removing existing .venv..."
    rm -rf .venv
fi

# 仮想環境を作成
echo "Creating virtual environment..."
"$PYTHON" -m venv .venv

# 仮想環境をアクティベート
# 実行時に作る仮想環境なので、shellcheck では中身を追わない
# shellcheck source=/dev/null
source .venv/bin/activate

# pipをアップグレード
echo "Upgrading pip..."
pip install --upgrade pip

# 開発依存関係をインストール
echo "Installing development dependencies..."
pip install -e ".[dev,test]"

echo "✅ Development environment setup complete!"
echo ""
echo "To activate the virtual environment, run:"
echo "  source .venv/bin/activate"
