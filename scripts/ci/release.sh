#!/usr/bin/env bash
# リリースの下書きと公開（GitHub Actions から使う。#27）
#
#   release.sh draft    main の最新コミットに向けて、リリースの下書きを作る（あれば作り直す）
#   release.sh publish  このコミットを公開する（タグはここで打たれる）。下書きがなければ作って公開する
#
# 必要な環境変数: REPO（owner/repo）、SHA（対象のコミット）、GH_TOKEN
# タグは日付形式: vYYYY.MM.DD（日本時間）。同じ日に 2 回目以降は vYYYY.MM.DD.2, .3 ...
#
# 下書きのタグ名は仮のもの。公開するときに、その時点で空いている名前と、その時点の最新の公開リリースからの
# 変更点で付け直す。これで、prd のデプロイ中に main が進んでも、タグの順番がデプロイの順番とずれず、
# 変更点が 2 つのリリースに重複しない。
set -euo pipefail

: "${REPO:?}" "${SHA:?}" "${GH_TOKEN:?}"

# 全リリース（全ページを 1 つの配列にまとめる。--jq はページごとに動くので使わない）
all_releases() {
    gh api --paginate --slurp "repos/${REPO}/releases" | jq 'add // []'
}

# 使用済みのタグ名: 実在するタグと、公開済みのリリース。下書きの名前は仮なので含めない
used_tags() {
    gh api --paginate --slurp "repos/${REPO}/tags" | jq -r 'add // [] | .[].name'
    all_releases | jq -r '.[] | select(.draft | not) | .tag_name'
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

# 最新の公開済みリリースのタグ。まだなければ空（404 の本文を拾わないよう、v で始まるものだけを使う）
latest_published() {
    local prev
    prev=$(gh api "repos/${REPO}/releases/latest" --jq .tag_name 2>/dev/null) || prev=""
    [[ "$prev" == v* ]] || prev=""
    printf '%s' "$prev"
}

# 最新の公開済みリリースからの変更点（マージされた PR の一覧）を作る
notes_for() {
    local tag=$1 prev args
    prev=$(latest_published)
    args=(-f tag_name="$tag" -f target_commitish="$SHA")
    if [ -n "$prev" ]; then
        args+=(-f previous_tag_name="$prev")
    fi
    gh api -X POST "repos/${REPO}/releases/generate-notes" "${args[@]}" --jq .body
}

draft() {
    local latest old tag notes
    latest=$(gh api "repos/${REPO}/commits/main" --jq .sha)
    if [ "$latest" != "$SHA" ]; then
        echo "::notice::main の最新（${latest:0:7}）ではないため、下書きは作りません（新しいコミットの実行に任せる）"
        return 0
    fi
    # 下書きは常に 1 つだけにする
    old=$(all_releases | jq -r '[.[] | select(.draft)] | .[0].tag_name // empty')
    tag=$(next_tag)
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
    local drafts mine other other_target tag notes
    drafts=$(all_releases | jq -c '[.[] | select(.draft) | {tag: .tag_name, target: .target_commitish}]')
    mine=$(jq -r --arg s "$SHA" '[.[] | select(.target == $s)] | .[0].tag // empty' <<<"$drafts")

    # 公開するコミット以外の下書きは、仮の名前（v で始まらない）に退けて、これから付ける名前とぶつからないようにする。
    # その下書きは、自分が公開されるときに改めて名前を付け直す
    while IFS=$'\t' read -r other other_target; do
        [ -z "$other" ] && continue
        gh release edit "$other" --repo "$REPO" --tag "draft-${other_target:0:7}" --draft=true >/dev/null
    done < <(jq -r --arg s "$SHA" '.[] | select(.target != $s) | [.tag, .target] | @tsv' <<<"$drafts")

    tag=$(next_tag)
    notes=$(notes_for "$tag")
    if [ -n "$mine" ]; then
        gh release edit "$mine" --repo "$REPO" --tag "$tag" --title "$tag" --notes "$notes" --draft=false --latest >/dev/null
        echo "リリースを公開しました: ${tag}（${SHA:0:7}）"
    else
        # 下書きがない（main が進んで下書きが新しいコミットに付け替えられた場合など）: その場で作って公開する
        gh release create "$tag" --repo "$REPO" --target "$SHA" --title "$tag" --notes "$notes" --latest >/dev/null
        echo "リリースを作って公開しました: ${tag}（${SHA:0:7}）"
    fi
}

case "${1:-}" in
    draft) draft ;;
    publish) publish ;;
    *)
        echo "Usage: $0 draft|publish" >&2
        exit 1
        ;;
esac
