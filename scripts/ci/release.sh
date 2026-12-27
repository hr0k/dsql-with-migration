#!/usr/bin/env bash
# リリースの下書きと公開（GitHub Actions から使う。#27）
#
#   release.sh draft    main の最新コミットに向けて、リリースの下書きを作る（あれば作り直す）
#   release.sh publish  このコミットの下書きを公開する（タグはここで打たれる）。下書きがなければ作って公開する
#
# 必要な環境変数: REPO（owner/repo）、SHA（対象のコミット）、GH_TOKEN
# タグは日付形式: vYYYY.MM.DD（日本時間）。同じ日に 2 回目以降は vYYYY.MM.DD.2, .3 ...
set -euo pipefail

: "${REPO:?}" "${SHA:?}" "${GH_TOKEN:?}"

# 既に使われているタグ名（公開済みのタグと、下書きの予定タグ）
used_tags() {
    gh api --paginate "repos/${REPO}/tags" --jq '.[].name'
    gh api --paginate "repos/${REPO}/releases" --jq '.[].tag_name'
}

# 今日の日付で、まだ使われていないタグ名を返す
next_tag() {
    local base used n=2 tag
    base="v$(TZ=Asia/Tokyo date +%Y.%m.%d)"
    used=$(used_tags | sort -u)
    tag=$base
    while grep -qxF "$tag" <<<"$used"; do
        tag="${base}.${n}"
        n=$((n + 1))
    done
    printf '%s' "$tag"
}

# 前回の公開済みリリースからの変更点（マージされた PR の一覧）を作る
notes_for() {
    local tag=$1 prev args
    prev=$(gh api "repos/${REPO}/releases/latest" --jq .tag_name 2>/dev/null || true)
    args=(-f tag_name="$tag" -f target_commitish="$SHA")
    if [ -n "$prev" ]; then
        args+=(-f previous_tag_name="$prev")
    fi
    gh api -X POST "repos/${REPO}/releases/generate-notes" "${args[@]}" --jq .body
}

# 下書きのリリース（予定タグ名）を 1 つ返す。なければ空
current_draft() {
    gh api --paginate "repos/${REPO}/releases" --jq '[.[] | select(.draft)] | .[0].tag_name // empty'
}

draft() {
    local latest tag old notes
    latest=$(gh api "repos/${REPO}/commits/main" --jq .sha)
    if [ "$latest" != "$SHA" ]; then
        echo "::notice::main の最新（${latest:0:7}）ではないため、下書きは作りません（新しいコミットの実行に任せる）"
        return 0
    fi
    old=$(current_draft)
    # 下書きは常に 1 つだけにする。今日の日付の下書きがあればタグ名を引き継ぎ、なければ付け直す
    if [ -n "$old" ] && [[ "$old" == "v$(TZ=Asia/Tokyo date +%Y.%m.%d)"* ]]; then
        tag=$old
    else
        tag=$(next_tag)
    fi
    notes=$(notes_for "$tag")
    if [ -n "$old" ]; then
        gh release edit "$old" --repo "$REPO" --tag "$tag" --target "$SHA" --title "$tag" --notes "$notes" --draft=true >/dev/null
        echo "リリースの下書きを更新しました: ${tag}（${SHA:0:7}）"
    else
        gh release create "$tag" --repo "$REPO" --draft --target "$SHA" --title "$tag" --notes "$notes" >/dev/null
        echo "リリースの下書きを作りました: ${tag}（${SHA:0:7}）"
    fi
}

publish() {
    local tag notes
    tag=$(gh api --paginate "repos/${REPO}/releases" \
        --jq "[.[] | select(.draft and .target_commitish == \"${SHA}\")] | .[0].tag_name // empty")
    if [ -n "$tag" ]; then
        gh release edit "$tag" --repo "$REPO" --draft=false --latest >/dev/null
        echo "リリースを公開しました: ${tag}（${SHA:0:7}）"
        return 0
    fi
    # 下書きがない（手動で Release を実行した場合など）: その場で作って公開する
    tag=$(next_tag)
    notes=$(notes_for "$tag")
    gh release create "$tag" --repo "$REPO" --target "$SHA" --title "$tag" --notes "$notes" --latest >/dev/null
    echo "リリースを作って公開しました: ${tag}（${SHA:0:7}）"
}

case "${1:-}" in
    draft) draft ;;
    publish) publish ;;
    *)
        echo "Usage: $0 draft|publish" >&2
        exit 1
        ;;
esac
