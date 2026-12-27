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

echo -e "${GREEN}🚀 Deploying ${ENV}${NC}"
echo -e "${BLUE}   Stack: ${STACK_NAME}${NC}"

# タイムスタンプを生成（毎回変わるのでマイグレーションが必ずトリガーされる）
DEPLOYMENT_VERSION=$(date +%s)
readonly DEPLOYMENT_VERSION

# GitHub Actions では対話できないため変更セットの確認を省く（承認は GitHub Environments で行う）。
# 手元のシェルで CI=true が設定されていても確認が飛ばないよう、GITHUB_ACTIONS で判定する
CONFIRM_ARGS=()
if [ "${GITHUB_ACTIONS:-}" = "true" ]; then
    CONFIRM_ARGS=(--no-confirm-changeset)
fi

sam build
# S3 の成果物はスタックごとに分ける（分けないと、削除のときに同じ中身の別のスタックの成果物まで消える）
sam deploy --config-file "$CONFIG_FILE" --stack-name "$STACK_NAME" --s3-prefix "$STACK_NAME" \
    --parameter-overrides "Environment=$ENV DeploymentVersion=$DEPLOYMENT_VERSION" \
    ${CONFIRM_ARGS[@]+"${CONFIRM_ARGS[@]}"}  # 空配列でも bash 3.2 の set -u で落ちない書き方

echo -e "${GREEN}✅ Deployed: ${STACK_NAME}${NC}"
