#!/usr/bin/env bash
# destroy.sh が共有の環境を消さないことと、dsql-migrate.sh が関数の失敗を見逃さないことのテスト。
# AWS CLI と SAM CLI を偽物に置き換えるので、AWS には触らない。CI（Lint & Test）でも実行する。手元では: ./scripts/lib/test_scripts.sh
set -euo pipefail

repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
tmp=$(mktemp -d)
trap 'rm -r "$tmp"' EXIT
unset STACK_NAME MISE_TASK_NAME

mkdir -p "$tmp/app/samconfig" "$tmp/bin"
cp -R "$repo/scripts" "$tmp/app/scripts"
for name in alice bob dev prd; do
    echo 'profile = "dummy"' > "$tmp/app/samconfig/${name}.toml"
done

cat > "$tmp/bin/aws" <<'FAKE'
#!/usr/bin/env bash
echo "$*" >> "$FAKE_LOG"
case "$*" in
    *"query Stacks[0].StackId"*) echo "arn:aws:cloudformation:region-x:000000000000:stack/s/id" ;;
    *"ParameterKey=='Environment'"*) echo "$FAKE_STACK_ENV" ;;
    *"lambda invoke"*)
        echo '{"errorMessage":"boom"}' > "${@: -3:1}"
        echo "$FAKE_FUNCTION_ERROR"
        ;;
    *) ;;
esac
FAKE
cat > "$tmp/bin/sam" <<'FAKE'
#!/usr/bin/env bash
echo "sam $*" >> "$FAKE_LOG"
exit "$FAKE_SAM_EXIT"
FAKE
chmod +x "$tmp/bin/aws" "$tmp/bin/sam"
export PATH="$tmp/bin:$PATH" FAKE_LOG="$tmp/aws.log" FAKE_STACK_ENV=alice FAKE_FUNCTION_ERROR=None FAKE_SAM_EXIT=0

failed=0
# 使い方: expect <ok|ng> <説明> <コマンド...>
expect() {
    local want=$1 label=$2 got=ok
    shift 2
    : > "$FAKE_LOG"
    "$@" > /dev/null 2>&1 < /dev/null || got=ng
    if [ "$got" != "$want" ]; then
        echo "❌ ${label}: expected ${want}, got ${got}"
        failed=1
    fi
}
# 削除の呼び出しがないこと
no_delete() {
    if grep -q 'delete' "$FAKE_LOG"; then
        echo "❌ $1: 削除が呼ばれた"
        failed=1
    fi
}

destroy="$tmp/app/scripts/destroy.sh"
for name in dev stg prd prd2 prod dev-alice alice-prd example ../dev Alice; do
    expect ng "destroy ${name}" "$destroy" "$name" --yes
    no_delete "destroy ${name}"
done
expect ng "destroy STACK_NAME 指定" env STACK_NAME=prd-app "$destroy" alice --yes
no_delete "destroy STACK_NAME 指定"
expect ng "destroy 確認なし" "$destroy" alice
no_delete "destroy 確認なし"
expect ng "destroy Environment 不一致" "$destroy" bob --yes
no_delete "destroy Environment 不一致"
expect ok "destroy 個人環境" "$destroy" alice --yes
if ! grep -qx 'sam delete --stack-name alice-app --region region-x --profile dummy --no-prompts' "$FAKE_LOG"; then
    echo "❌ destroy 個人環境: sam delete の呼び出しが違う"
    failed=1
fi
export FAKE_SAM_EXIT=1
expect ng "destroy スタックの削除の失敗" "$destroy" alice --yes
export FAKE_SAM_EXIT=0

expect ok "dsql-migrate 成功" "$tmp/app/scripts/dsql-migrate.sh" alice
export FAKE_FUNCTION_ERROR=Unhandled
expect ng "dsql-migrate 関数の失敗" "$tmp/app/scripts/dsql-migrate.sh" alice

[ "$failed" -eq 0 ] && echo "✅ script tests passed"
exit "$failed"
