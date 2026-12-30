#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

usage() {
    echo "Usage: ./scripts/migrate.sh <env> [status [--check] | apply [--dry-run]]"
    echo "手元から、環境の DSQL クラスタに対してマイグレーションの CLI（python -m dsql_migrate）を動かす"
    echo "  例: ./scripts/migrate.sh dev status --check"
    echo "      ./scripts/migrate.sh my-env apply --dry-run"
    echo "コマンドを省くと status。接続先とリージョンはスタックの出力から、AWS プロファイルは samconfig/<env>.toml から読む"
}

if [ "${1:-}" = "-h" ] || [ "${1:-}" = "--help" ]; then
    usage
    exit 0
fi

# STACK_NAME は環境（dev / stg / prd）ごとに違うので、環境で共通の .env には書かせない。
# 書かれていると、別の環境のスタックへ接続・マイグレーションしてしまうため
if [ -f .env ] && grep -qE '^[[:space:]]*(export[[:space:]]+)?STACK_NAME[[:space:]]*=' .env; then
    echo "❌ .env に STACK_NAME は書かないでください（環境ごとに違うため）。必要なら実行時に STACK_NAME=... を付けてください"
    exit 1
fi

# shellcheck source=scripts/lib/dotenv.sh
. scripts/lib/dotenv.sh
load_repo_dotenv

if [ $# -eq 0 ]; then
    echo "❌ Environment name required"
    usage
    echo "Available: $(find samconfig -maxdepth 1 -name '*.toml' -exec basename {} .toml \; 2>/dev/null | sort | tr '\n' ' ')"
    exit 1
fi

ENV=$1
shift
if [ $# -eq 0 ]; then
    set -- status
fi

DIRNAME=$(basename "$(pwd)")
# STACK_NAME を渡すとそれを使う（deploy.sh と同じ。Actions とローカルで同じスタックを指すため）
STACK_NAME="${STACK_NAME:-${ENV}-${DIRNAME}}"
CONFIG_FILE="samconfig/${ENV}.toml"

if [ ! -f "$CONFIG_FILE" ]; then
    echo "❌ Config file not found: ${CONFIG_FILE}"
    exit 1
fi

AWS_PROFILE=$(grep -E "^profile" "$CONFIG_FILE" | sed 's/#.*//' | sed 's/.*= *"\([^"]*\)".*/\1/')
if [ -z "$AWS_PROFILE" ]; then
    echo "❌ Error: Could not find AWS profile in ${CONFIG_FILE}"
    exit 1
fi

# 共有の環境（dev / stg / prd）には決まった流れ（Actions）で入れる。手元から流すときは確かめる
if [ "$1" = "apply" ] && [[ " $* " != *" --dry-run "* ]]; then
    case $ENV in
        dev | stg | prd)
            if [ ! -t 0 ]; then
                echo "❌ 共有の環境（${ENV}）への apply は、端末から確かめて流してください"
                exit 1
            fi
            read -r -p "⚠️  共有の環境（${ENV}）にマイグレーションを流します。続けるなら環境名を入力: " answer
            if [ "$answer" != "$ENV" ]; then
                echo "中止しました"
                exit 1
            fi
            ;;
    esac
fi

PYTHON="${PYTHON:-.venv/bin/python}"
if [ ! -x "$PYTHON" ]; then
    echo "❌ ${PYTHON} がありません。先に mise setup で .venv を作ってください（PYTHON=... で変えられます）"
    exit 1
fi

echo "🔍 Retrieving DSQL cluster endpoint from stack: ${STACK_NAME}" >&2
echo "   Using AWS profile: ${AWS_PROFILE}" >&2

DSQL_ENDPOINT=$(aws cloudformation describe-stacks \
    --stack-name "$STACK_NAME" \
    --profile "$AWS_PROFILE" \
    --query "Stacks[0].Outputs[?OutputKey=='DSQLClusterEndpoint'].OutputValue" \
    --output text 2>/dev/null) || DSQL_ENDPOINT=""

if [ -z "$DSQL_ENDPOINT" ] || [ "$DSQL_ENDPOINT" == "None" ]; then
    echo "❌ DSQL endpoint not found. Deploy stack first: ./scripts/deploy.sh ${ENV}"
    exit 1
fi

# リージョンはスタックの ARN から取る
STACK_ID=$(aws cloudformation describe-stacks \
    --stack-name "$STACK_NAME" \
    --profile "$AWS_PROFILE" \
    --query "Stacks[0].StackId" \
    --output text)
AWS_REGION=$(cut -d: -f4 <<<"$STACK_ID")

echo "" >&2

AWS_PROFILE="$AWS_PROFILE" \
    AWS_REGION="$AWS_REGION" \
    DSQL_CLUSTER_ENDPOINT="$DSQL_ENDPOINT" \
    PYTHONPATH="src/layers/common${PYTHONPATH:+:${PYTHONPATH}}" \
    exec "$PYTHON" -m dsql_migrate "$@"
