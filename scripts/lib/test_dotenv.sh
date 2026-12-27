#!/usr/bin/env bash
# load_dotenv のテスト。CI（Lint & Test）でも実行する。手元では: ./scripts/lib/test_dotenv.sh
# shellcheck disable=SC2016  # 展開されないことを確かめるため、あえて単一引用符で書く
set -euo pipefail

# shellcheck source=scripts/lib/dotenv.sh
. "$(dirname "${BASH_SOURCE[0]}")/dotenv.sh"

tmp=$(mktemp)
shadow=$(mktemp)
trap 'rm "$tmp" "$shadow"' EXIT

printf '%s\n' \
    '# comment' \
    '' \
    'KEY = value' \
    'A="x y"' \
    "B='z'" \
    'export C=1' \
    'SPACES=a b c' \
    'HASH=a#b' \
    'INLINE=v # comment' \
    'QUOTED="q # in" # comment' \
    'EMPTY= # comment' \
    'CMD=$(whoami) `id` $HOME' \
    'EQ=a=b' \
    'ESC_QUOTE="a\"b" # comment' \
    'ESC_BS="a\\b"' \
    'ESC_NL="a\nb"' \
    'ESC_DOLLAR="a\$b"' \
    'ESC_OTHER="a\qb"' \
    "SQ_NO_ESC='a\\\"b'" \
    'EMPTY_QUOTED=""' \
    'AFTER_QUOTE="x"#c' \
    'OVERRIDE=from-file' \
    'file=f' \
    '1BAD=x' \
    'no-equal' \
    '_dotenv_no=BASH_VERSINFO[$(printf EXECUTED >&2)0]' \
    '_dotenv_out=x' \
    'OPTIND=BASH_VERSINFO[$(printf EXECUTED >&2)0]' \
    'RANDOM=BASH_VERSINFO[$(printf EXECUTED >&2)0]' \
    'LINENO=BASH_VERSINFO[$(printf EXECUTED >&2)0]' \
    'AFTER_RESERVED=ok' > "$tmp"
printf 'CRLF=crlf\r\n\r\nLAST=no-newline' >> "$tmp"

export OVERRIDE=from-env
stderr=$(load_dotenv "$tmp" 2>&1 >/dev/null; true)
load_dotenv "$tmp" 2>/dev/null

failed=0
check() {
    if [ "${!1-<unset>}" != "$2" ]; then
        echo "❌ $1: expected [$2], got [${!1-<unset>}]"
        failed=1
    fi
}

check KEY value
check A 'x y'
check B z
check C 1
check SPACES 'a b c'
check HASH 'a#b'
check INLINE v
check QUOTED 'q # in'
check EMPTY ''
check CMD '$(whoami) `id` $HOME'
check EQ 'a=b'
# 以下は mise の解釈と同じ結果になることを確かめたもの
check ESC_QUOTE 'a"b'
check ESC_BS 'a\b'
check ESC_NL $'a\nb'
check ESC_DOLLAR 'a$b'
check ESC_OTHER 'a\qb'
check SQ_NO_ESC 'a\"b'
check EMPTY_QUOTED ''
check AFTER_QUOTE 'x#c'
check OVERRIDE from-file
check file f
check CRLF crlf
check LAST no-newline
# 内部用の _dotenv_* と、シェルの特殊変数（OPTIND・RANDOM など）は拒否し、値が評価されない（コマンドが実行されない）こと
check AFTER_RESERVED ok
if [[ $stderr == *EXECUTED* ]]; then
    echo "❌ 予約名・特殊変数の値が評価され、コマンドが実行された"
    failed=1
fi

# 検査用のローカル変数と同じ名前の整数変数があっても、検査が欺かれないこと
printf '%s\n' \
    'decl=BASH_VERSINFO[$(printf EXECUTED >&2)0]' \
    'flags=BASH_VERSINFO[$(printf EXECUTED >&2)0]' > "$shadow"
# shellcheck disable=SC2034  # 同名の整数変数を用意するためだけに宣言する
shadow_err=$(declare -i decl=0 flags=0; load_dotenv "$shadow" 2>&1 >/dev/null; true)
if [[ $shadow_err == *EXECUTED* ]]; then
    echo "❌ 同名の整数変数で検査が欺かれ、コマンドが実行された"
    failed=1
fi

[ "$failed" -eq 0 ] && echo "✅ dotenv tests passed"
exit "$failed"
