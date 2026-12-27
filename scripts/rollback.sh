#!/usr/bin/env bash
# prd を前のリリースに戻す（#27）。手元から AWS には触らず、Actions の Deploy をそのタグで起動するだけ。
# デプロイは Actions の中で、いつもの OIDC のロールと prd の承認を通して行われる。
#
# 使い方: ./scripts/rollback.sh v2026.12.20
#   リリースの一覧: gh release list
set -euo pipefail

if [ $# -ne 1 ] || [ "${1:-}" = "-h" ] || [ "${1:-}" = "--help" ]; then
    echo "Usage: $0 <リリースのタグ（例: v2026.12.20）>"
    exit 1
fi

readonly TAG=$1

if [[ "$TAG" != v* ]]; then
    echo "❌ リリースのタグ（v で始まるもの）を指定してください: ${TAG}"
    exit 1
fi

state=$(gh release view "$TAG" --json isDraft -q 'if .isDraft then "draft" else "ok" end' 2>/dev/null || true)
if [ "$state" != "ok" ]; then
    echo "❌ 公開済みのリリースが見つかりません: ${TAG}（gh release list で確認してください）"
    exit 1
fi

echo "⏪ prd を ${TAG} に戻すデプロイを起動します（Actions で prd の承認が必要です）"
gh workflow run deploy.yml --ref "$TAG" -f environment=prd
echo "✅ 起動しました。進み具合: gh run list -w deploy.yml -L 1"
echo "   DB のマイグレーションは戻りません（前方のみ）。DB を直すときは新しいマイグレーションファイルを足してください"
