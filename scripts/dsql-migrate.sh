#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

if [ "${1:-}" = "-h" ] || [ "${1:-}" = "--help" ]; then
    echo "Usage: ./scripts/dsql-migrate.sh <env>"
    echo "デプロイ済みの DSQL クラスタでマイグレーションを実行する"
    exit 0
fi

# STACK_NAME は環境（dev / stg / prd）ごとに違うので、環境で共通の .env には書かせない。
# 書かれていると、別の環境のスタックへ接続・マイグレーションしてしまうため
if [ -f .env ] && grep -qE '^[[:space:]]*(export[[:space:]]+)?STACK_NAME[[:space:]]*=' .env; then
    echo "❌ .env に STACK_NAME は書かないでください（環境ごとに違うため）。必要なら実行時に STACK_NAME=... を付けてください"
    exit 1
fi

# mise と同じく .env があれば読み込む（mise から呼ばれたときは mise が読み込み済み）
# shellcheck source=scripts/lib/dotenv.sh
. scripts/lib/dotenv.sh
load_repo_dotenv

if [ $# -eq 0 ]; then
    echo "❌ Environment name required"
    echo "Usage: ./scripts/dsql-migrate.sh <env>"
    echo "Available: $(find samconfig -maxdepth 1 -name '*.toml' -exec basename {} .toml \; 2>/dev/null | sort | tr '\n' ' ')"
    exit 1
fi

ENV=$1
DIRNAME=$(basename "$(pwd)")
# STACK_NAME を渡すとそれを使う（deploy.sh と同じ。Actions とローカルで同じスタックを指すため）
STACK_NAME="${STACK_NAME:-${ENV}-${DIRNAME}}"
CONFIG_FILE="samconfig/${ENV}.toml"

if [ ! -f "$CONFIG_FILE" ]; then
    echo "❌ Config file not found: ${CONFIG_FILE}"
    exit 1
fi

# Get AWS profile from config file
# profile の行がないとき、何も出さずに終わらないよう || true を付けて下で知らせる
AWS_PROFILE=$(grep -E "^profile" "$CONFIG_FILE" | sed 's/#.*//' | sed 's/.*= *"\([^"]*\)".*/\1/' || true)

if [ -z "$AWS_PROFILE" ]; then
    echo "❌ Error: Could not find AWS profile in ${CONFIG_FILE}"
    exit 1
fi

# Lambda function name is fixed in template.yaml
FUNCTION_NAME="${STACK_NAME}-DBMigrationFunction"

echo "🔍 DB Migration Function: ${FUNCTION_NAME}"
echo "   Using AWS profile: ${AWS_PROFILE}"
echo ""

# Invoke Lambda function
echo "🔧 Running database migration..."
echo ""

PAYLOAD_FILE=$(mktemp)
trap 'rm "$PAYLOAD_FILE"' EXIT

# aws lambda invoke は、関数の中で例外が出ても終了コード 0 を返すので、FunctionError を見る。
# 読み取りの待ち時間は関数のタイムアウト（300 秒）より長くし、再試行はしない
# （CLI の既定は 60 秒で打ち切って呼び直すため、マイグレーションが二重に動く）
if ! FUNCTION_ERROR=$(AWS_MAX_ATTEMPTS=1 aws lambda invoke \
    --function-name "$FUNCTION_NAME" \
    --profile "$AWS_PROFILE" \
    --payload '{}' \
    --cli-binary-format raw-in-base64-out \
    --cli-read-timeout 330 \
    --query FunctionError \
    --output text \
    "$PAYLOAD_FILE"); then
    echo "❌ Lambda を呼び出せませんでした（上の AWS CLI のエラーを確認してください）"
    exit 1
fi

# 応答を表示する（JSON でない、または jq がない場合はそのまま）
jq . "$PAYLOAD_FILE" 2>/dev/null || cat "$PAYLOAD_FILE"
echo ""

if [ "$FUNCTION_ERROR" != "None" ]; then
    echo "❌ Migration failed (FunctionError: ${FUNCTION_ERROR})。詳しくは CloudWatch Logs の /aws/lambda/${FUNCTION_NAME} を確認してください"
    exit 1
fi

echo "✅ Migration completed!"
