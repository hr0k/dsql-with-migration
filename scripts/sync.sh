#!/usr/bin/env bash
set -euo pipefail

readonly RED='\033[0;31m'
readonly GREEN='\033[0;32m'
readonly BLUE='\033[0;34m'
readonly YELLOW='\033[0;33m'
readonly NC='\033[0m'

if [ $# -eq 0 ]; then
    echo -e "${RED}Error: Environment name required${NC}"
    echo "Usage: $0 <environment> [--watch]"
    echo "Example: $0 dev --watch"
    exit 1
fi

readonly ENV=$1
readonly WATCH_MODE=${2:-}
DIRNAME=$(basename "$(pwd)")
readonly DIRNAME
# STACK_NAME を渡すとそれを使う（Actions とローカルで同じスタックを指すため）
readonly STACK_NAME="${STACK_NAME:-${ENV}-${DIRNAME}}"
readonly CONFIG_FILE="samconfig/${ENV}.toml"

if [ ! -f "$CONFIG_FILE" ]; then
    echo -e "${RED}Error: Config file not found: ${CONFIG_FILE}${NC}"
    find samconfig -maxdepth 1 -name '*.toml' 2>/dev/null | sort | sed 's/^/  /'
    exit 1
fi

if [ "$ENV" == "prd" ]; then
    echo -e "${YELLOW}⚠️  Warning: sam sync in production is not recommended${NC}"
    read -p "Continue? (yes/no): " -r
    [[ ! $REPLY =~ ^[Yy][Ee][Ss]$ ]] && exit 1
fi

echo -e "${GREEN}🔄 Syncing ${ENV}${NC}"
echo -e "${BLUE}   Stack: ${STACK_NAME}${NC}"
[ "$WATCH_MODE" == "--watch" ] && echo -e "${BLUE}   Mode: Watch${NC}"

# タイムスタンプを生成（毎回変わるのでマイグレーションが必ずトリガーされる）
DEPLOYMENT_VERSION=$(date +%s)
readonly DEPLOYMENT_VERSION

sam build
# S3 の成果物はスタックごとに分ける（deploy.sh と同じ）
sam sync --config-file "$CONFIG_FILE" --stack-name "$STACK_NAME" --s3-prefix "$STACK_NAME" \
    --parameter-overrides "Environment=$ENV DeploymentVersion=$DEPLOYMENT_VERSION" ${WATCH_MODE:+"$WATCH_MODE"}

echo -e "${GREEN}✅ Synced: ${STACK_NAME}${NC}"
