#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

if [ "${1:-}" = "-h" ] || [ "${1:-}" = "--help" ]; then
    echo "Usage: ./scripts/dsql-token.sh <env>"
    echo "DBeaver 用の DSQL 認証トークンを生成する"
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
    echo "Usage: ./scripts/dsql-token.sh <env>"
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

echo "🔍 Retrieving DSQL cluster endpoint from stack: ${STACK_NAME}"
echo "   Using AWS profile: ${AWS_PROFILE}"
echo ""

# Get DSQL endpoint from CloudFormation outputs
# 失敗（スタックがない・認証切れなど）の理由は AWS CLI のエラーをそのまま見せる
if ! DSQL_ENDPOINT=$(aws cloudformation describe-stacks \
    --stack-name "$STACK_NAME" \
    --profile "$AWS_PROFILE" \
    --query "Stacks[0].Outputs[?OutputKey=='DSQLClusterEndpoint'].OutputValue" \
    --output text); then
    echo "❌ スタックの情報を取得できませんでした。認証（aws sso login など）と、デプロイ済みか（./scripts/deploy.sh ${ENV}）を確認してください"
    exit 1
fi

if [ -z "$DSQL_ENDPOINT" ] || [ "$DSQL_ENDPOINT" == "None" ]; then
    echo "❌ DSQL endpoint not found. Deploy stack first: ./scripts/deploy.sh ${ENV}"
    exit 1
fi

# Get AWS region from stack (extract from StackId ARN)
if ! STACK_ID=$(aws cloudformation describe-stacks \
    --stack-name "$STACK_NAME" \
    --profile "$AWS_PROFILE" \
    --query "Stacks[0].StackId" \
    --output text); then
    echo "❌ スタックのリージョンを取得できませんでした"
    exit 1
fi
AWS_REGION=$(cut -d: -f4 <<< "$STACK_ID")

echo "✅ Found DSQL cluster:"
echo "   Endpoint: ${DSQL_ENDPOINT}"
echo "   Region: ${AWS_REGION}"
echo ""

# Generate authentication token
echo "🔑 Generating authentication token (expires in 3600 seconds)..."
TOKEN=$(aws dsql generate-db-connect-admin-auth-token \
    --region "$AWS_REGION" \
    --hostname "$DSQL_ENDPOINT" \
    --expires-in 3600 \
    --profile "$AWS_PROFILE")

# Copy token to clipboard (macOS)
if command -v pbcopy &> /dev/null; then
    echo "${TOKEN}" | pbcopy
    echo "📋 Token copied to clipboard!"
fi

echo ""
echo "✅ DBeaver Connection Settings:"
echo "  Host:     ${DSQL_ENDPOINT}"
echo "  Port:     5432"
echo "  Database: postgres"
echo "  Username: admin"
echo "  Password: <use token below>"
echo ""
echo "🔑 Auth Token (expires in 1 hour):"
echo "${TOKEN}"
echo ""
echo "⚠️  Run './scripts/dsql-token.sh ${ENV}' again when token expires"
