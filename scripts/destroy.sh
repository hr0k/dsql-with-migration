#!/usr/bin/env bash
# 個人環境のスタックを削除する（#26）。dev / stg / prd などの共有の環境は消さない。
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

usage() {
    echo "Usage: ./scripts/destroy.sh <個人環境の名前> [--yes]"
    echo "個人環境のスタックを、DSQL クラスタとバックアップも含めて削除する（元に戻せない）"
    echo "  --yes  確認を省く"
}

fail() {
    echo "❌ $1" >&2
    exit 1
}

ENV=''
ASSUME_YES=false
for arg in "$@"; do
    case $arg in
        -h | --help)
            usage
            exit 0
            ;;
        --yes) ASSUME_YES=true ;;
        -*) fail "不明なオプションです: ${arg}" ;;
        *)
            [ -z "$ENV" ] || fail "環境は 1 つだけ指定してください"
            ENV=$arg
            ;;
    esac
done
if [ -z "$ENV" ]; then
    usage
    exit 1
fi

# ---- 消してよいのは個人環境だけ ----
# 名前は英小文字で始まる英小文字・数字・ハイフン。共有の環境の名前を含むもの（prd2 や dev-xxx も）は拒否する
[[ $ENV =~ ^[a-z][a-z0-9-]{1,19}$ ]] || fail "個人環境の名前の形ではありません: ${ENV}"
if [[ "-${ENV}-" =~ -(dev|develop|stg|stage|staging|prd|prod|production|main|example|ci)[0-9]*- ]]; then
    fail "${ENV} は共有の環境（または予約された名前）なので削除しません"
fi

# STACK_NAME で別の環境のスタックを指せないようにする
[ -z "${STACK_NAME:-}" ] || fail "STACK_NAME は指定できません（スタック名は <環境名>-<ディレクトリ名>）"
if [ -f .env ] && grep -qE '^[[:space:]]*(export[[:space:]]+)?STACK_NAME[[:space:]]*=' .env; then
    fail ".env に STACK_NAME は書かないでください"
fi

# mise と同じく .env があれば読み込む（mise から呼ばれたときは mise が読み込み済み）
# shellcheck source=scripts/lib/dotenv.sh
. scripts/lib/dotenv.sh
load_repo_dotenv

CONFIG_FILE="samconfig/${ENV}.toml"
[ -f "$CONFIG_FILE" ] || fail "Config file not found: ${CONFIG_FILE}"
AWS_PROFILE=$(grep -E "^profile" "$CONFIG_FILE" | sed 's/#.*//' | sed 's/.*= *"\([^"]*\)".*/\1/' || true)
[ -n "$AWS_PROFILE" ] || fail "${CONFIG_FILE} に profile がありません"

STACK="${ENV}-$(basename "$(pwd)")"

# 復旧ポイントを消した後で止まらないよう、削除に使う SAM CLI があることを先に確かめる
command -v sam > /dev/null || fail "SAM CLI（sam）がありません"

aws_() {
    aws "$@" --profile "$AWS_PROFILE"
}

if ! STACK_ID=$(aws_ cloudformation describe-stacks --stack-name "$STACK" \
    --query "Stacks[0].StackId" --output text); then
    fail "スタック ${STACK} を取得できませんでした（上の AWS CLI のエラーを確認してください）"
fi
REGION=$(cut -d: -f4 <<< "$STACK_ID")

# スタックを作ったときの Environment パラメータが名前と一致することも確かめる
STACK_ENV=$(aws_ cloudformation describe-stacks --stack-name "$STACK" \
    --query "Stacks[0].Parameters[?ParameterKey=='Environment'].ParameterValue | [0]" --output text)
[ "$STACK_ENV" = "$ENV" ] || fail "スタック ${STACK} の Environment は ${STACK_ENV} です（${ENV} ではないので削除しません）"

echo "削除するスタック: ${STACK}（リージョン: ${REGION}、プロファイル: ${AWS_PROFILE}）"
echo "DSQL クラスタのデータと、バックアップの復旧ポイントもすべて消えます（元に戻せません）"
if [ "$ASSUME_YES" != "true" ]; then
    reply=''
    read -r -p "続けるには環境名（${ENV}）を入力してください: " reply || true
    [ "$reply" = "$ENV" ] || fail "中止しました"
fi

# 復旧ポイントが残っているとバックアップボールトを削除できず、スタックの削除が失敗する
VAULT=$(aws_ cloudformation list-stack-resources --stack-name "$STACK" \
    --query "StackResourceSummaries[?LogicalResourceId=='DSQLBackupVault' && ResourceStatus!='DELETE_COMPLETE'].PhysicalResourceId" \
    --output text)

recovery_points() {
    aws_ backup list-recovery-points-by-backup-vault --backup-vault-name "$VAULT" \
        --query "RecoveryPoints[].RecoveryPointArn" --output text
}

if [ -n "$VAULT" ] && [ "$VAULT" != "None" ]; then
    echo "🧹 バックアップの復旧ポイントを削除します..."
    points=$(recovery_points)
    for arn in $points; do
        [ "$arn" = "None" ] && continue
        aws_ backup delete-recovery-point --backup-vault-name "$VAULT" --recovery-point-arn "$arn"
    done
    # 削除は非同期なので、一覧が空になるまで待つ（最長およそ 5 分）
    for ((i = 0; ; i++)); do
        points=$(recovery_points)
        if [ -z "$points" ] || [ "$points" = "None" ]; then
            break
        fi
        [ "$i" -lt 60 ] || fail "復旧ポイントが残っています。少し待ってから再実行してください"
        sleep 5
    done
fi

echo "🗑️  スタックを削除します..."
# sam delete はデプロイに使った S3 の成果物も片付ける。S3 の場所はスタックのテンプレートから読ませたいので、
# --config-file は渡さない（samconfig に共有の s3_prefix があると、そのフォルダごと消えるため）
if ! sam delete --stack-name "$STACK" --region "$REGION" --profile "$AWS_PROFILE" --no-prompts; then
    fail "スタックの削除が完了しませんでした。理由は aws cloudformation describe-stack-events --stack-name ${STACK} --region ${REGION} --profile ${AWS_PROFILE} で確認してください"
fi

# マイグレーションの Lambda は削除中にも呼ばれるので、ロググループが作り直されて残ることがある
LOG_GROUP="/aws/lambda/${STACK}-DBMigrationFunction"
remaining=$(aws_ logs describe-log-groups --log-group-name-prefix "$LOG_GROUP" \
    --query "logGroups[?logGroupName=='${LOG_GROUP}'].logGroupName" --output text)
if [ "$remaining" = "$LOG_GROUP" ]; then
    aws_ logs delete-log-group --log-group-name "$LOG_GROUP"
fi

echo "✅ 削除しました: ${STACK}"
echo "   ${CONFIG_FILE} と samconfig/envmap.yaml の ${ENV} は、不要なら手で消してください"
