#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

if [ "${1:-}" = "-h" ] || [ "${1:-}" = "--help" ]; then
    echo "Usage: ./scripts/dsql-migrate.sh <env>"
    echo "デプロイ済みの DSQL クラスタでマイグレーションを実行する"
    exit 0
fi

# mise と同じく .env があれば読み込む
if [ -f .env ]; then
    # shellcheck source=scripts/lib/dotenv.sh
    . scripts/lib/dotenv.sh
    load_dotenv .env
fi

if [ $# -eq 0 ]; then
    echo "❌ Environment name required"
    echo "Usage: ./scripts/dsql-migrate.sh <env>"
    echo "Available: $(ls -1 samconfig/*.toml 2>/dev/null | xargs -n 1 basename | sed 's/.toml$//' | tr '\n' ' ')"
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
AWS_PROFILE=$(grep -E "^profile" "$CONFIG_FILE" | sed 's/#.*//' | sed 's/.*= *"\([^"]*\)".*/\1/')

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

aws lambda invoke \
    --function-name "$FUNCTION_NAME" \
    --profile "$AWS_PROFILE" \
    --payload '{}' \
    --cli-binary-format raw-in-base64-out \
    /dev/stdout | jq .

echo ""
echo "✅ Migration completed!"
