#!/usr/bin/env bash
set -euo pipefail

readonly RED='\033[0;31m'
readonly GREEN='\033[0;32m'
readonly BLUE='\033[0;34m'
readonly NC='\033[0m'

if [ $# -eq 0 ]; then
    echo -e "${RED}Error: Environment name required${NC}"
    echo "Usage: $0 <environment> (dev|stg|prd|ci)"
    exit 1
fi

readonly ENV=$1
readonly DIRNAME=$(basename "$(pwd)")
readonly STACK_NAME="${ENV}-${DIRNAME}"
readonly CONFIG_FILE="samconfig/${ENV}.toml"

if [ ! -f "$CONFIG_FILE" ]; then
    echo -e "${RED}Error: Config file not found: ${CONFIG_FILE}${NC}"
    ls -1 samconfig/*.toml 2>/dev/null | sed 's/^/  /'
    exit 1
fi

echo -e "${GREEN}🚀 Deploying ${ENV}${NC}"
echo -e "${BLUE}   Stack: ${STACK_NAME}${NC}"

# タイムスタンプを生成（毎回変わるのでマイグレーションが必ずトリガーされる）
readonly DEPLOYMENT_VERSION=$(date +%s)

sam build
sam deploy --config-file "$CONFIG_FILE" --stack-name "$STACK_NAME" \
    --parameter-overrides "Environment=$ENV DeploymentVersion=$DEPLOYMENT_VERSION"

echo -e "${GREEN}✅ Deployed: ${STACK_NAME}${NC}"
