# shellcheck shell=bash
# .env を mise に近い形で読み込む。source せず、値は評価しない（$VAR や $(...) は文字列のまま。mise と違い展開しない）。
# 引用符で囲んだ値は複数行にできる。
# 使い方: . scripts/lib/dotenv.sh && load_repo_dotenv   （リポジトリのルートで）

_dotenv_trim() {
    local _dotenv_s=$1
    _dotenv_s=${_dotenv_s#"${_dotenv_s%%[![:space:]]*}"}
    _dotenv_s=${_dotenv_s%"${_dotenv_s##*[![:space:]]}"}
    printf '%s' "$_dotenv_s"
}

# 引用符で始まる値を 1 文字ずつ読み、閉じ引用符までを _dotenv_out に入れる。
# ダブルクォート内は \" \\ \$ \n \t \r を解釈し（mise と同じ）、それ以外の \x はそのまま残す。
# シングルクォート内はエスケープなし。閉じ引用符がない場合は 1 を返す（呼び出し側で引用符なしとして扱う）。
_dotenv_unquote() {
    local _dotenv_s=$1 _dotenv_q=${1:0:1} _dotenv_i=1 _dotenv_c _dotenv_n
    _dotenv_out=''
    while (( _dotenv_i < ${#_dotenv_s} )); do
        _dotenv_c=${_dotenv_s:_dotenv_i:1}
        if [[ $_dotenv_q == '"' && $_dotenv_c == "\\" ]] && (( _dotenv_i + 1 < ${#_dotenv_s} )); then
            _dotenv_n=${_dotenv_s:_dotenv_i+1:1}
            case $_dotenv_n in
                '"' | "\\" | '$') _dotenv_out+=$_dotenv_n ;;
                n) _dotenv_out+=$'\n' ;;
                t) _dotenv_out+=$'\t' ;;
                r) _dotenv_out+=$'\r' ;;
                *) _dotenv_out+="\\$_dotenv_n" ;;
            esac
            _dotenv_i=$((_dotenv_i + 2))
            continue
        fi
        if [[ $_dotenv_c == "$_dotenv_q" ]]; then
            # 閉じ引用符の直後に空白なしで続く文字は値の続き（mise と同じ）。空白に続く # 以降はコメント
            local _dotenv_rest=${_dotenv_s:_dotenv_i+1}
            _dotenv_rest=${_dotenv_rest%%[[:space:]]#*}
            _dotenv_out+=$(_dotenv_trim "$_dotenv_rest")
            return 0
        fi
        _dotenv_out+=$_dotenv_c
        _dotenv_i=$((_dotenv_i + 1))
    done
    return 1
}

# 代入しても値が評価されない普通の変数なら 0 を返す。
# 未定義、または属性が export（-x）や大文字小文字変換（-l/-u）・trace（-t）だけの変数を普通とみなす。
# 整数（-i）・配列（-a/-A）・nameref（-n）・読み取り専用（-r）と、属性を持たない動的な特殊変数は拒否する
_dotenv_is_plain_var() {
    # 内部変数は _dotenv_* にする（検査対象と同じ名前のローカル変数が、元の変数を隠さないように）
    local _dotenv_decl _dotenv_flags
    case $1 in
        LINENO | BASH_ARGV0 | BASH_COMMAND | BASH_SUBSHELL | BASHPID | SRANDOM | EPOCHSECONDS | EPOCHREALTIME | HISTCMD | FUNCNAME | GROUPS | DIRSTACK | COMP_WORDBREAKS)
            return 1 ;;
    esac
    _dotenv_decl=$(declare -p "$1" 2>/dev/null) || return 0
    _dotenv_flags=${_dotenv_decl#declare -}
    _dotenv_flags=${_dotenv_flags%% *}
    [[ $_dotenv_flags != *[iaAnr]* ]]
}

# 変数名は .env 側のキーと衝突しないよう _dotenv_ を付ける
# リポジトリの .env を読む。mise のタスクから呼ばれたときは、mise が .env を読み込み済み
# （$VAR の展開にも対応）なので読み直さない。読み直すと mise の結果を上書きして壊すため
load_repo_dotenv() {
    if [ -n "${MISE_TASK_NAME:-}" ]; then
        return 0
    fi
    if [ -f .env ]; then
        load_dotenv .env
    fi
    return 0
}

load_dotenv() {
    local _dotenv_line _dotenv_key _dotenv_raw _dotenv_value _dotenv_quote _dotenv_next _dotenv_no=0

    while IFS= read -r _dotenv_line || [ -n "$_dotenv_line" ]; do
        _dotenv_no=$((_dotenv_no + 1))
        _dotenv_line=$(_dotenv_trim "${_dotenv_line%$'\r'}")

        case $_dotenv_line in
            '' | '#'*) continue ;;
            export[[:space:]]*) _dotenv_line=$(_dotenv_trim "${_dotenv_line#export}") ;;
        esac

        _dotenv_key=$(_dotenv_trim "${_dotenv_line%%=*}")
        if [[ $_dotenv_line != *=* || ! $_dotenv_key =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]]; then
            # 値が秘密情報のこともあるので、行の内容は出さない
            echo "⚠️  $1:${_dotenv_no}: 解釈できない行を読み飛ばします" >&2
            continue
        fi

        # ローダー内部の変数（_dotenv_*）を上書きさせない。上書きされると行番号の算術展開で
        # 値が評価され、コマンドが実行されてしまうため
        if [[ $_dotenv_key == _dotenv_* ]]; then
            echo "⚠️  $1:${_dotenv_no}: 予約された名前（_dotenv_*）のため読み飛ばします" >&2
            continue
        fi

        # bash の特殊変数（OPTIND・RANDOM など整数属性のもの、配列、nameref、読み取り専用）には代入しない。
        # 整数属性の変数への代入は値が算術評価され、コマンドが実行され得るため
        if ! _dotenv_is_plain_var "$_dotenv_key"; then
            echo "⚠️  $1:${_dotenv_no}: シェルの特殊変数（${_dotenv_key}）のため読み飛ばします" >&2
            continue
        fi

        _dotenv_raw=${_dotenv_line#*=}
        _dotenv_value=$(_dotenv_trim "$_dotenv_raw")
        _dotenv_quote=${_dotenv_value:0:1}

        if [[ $_dotenv_quote == [\"\'] ]]; then
            # "値" / '値'、および後ろに続く # コメント。閉じ引用符まで次の行を足していく（複数行の値）
            while ! _dotenv_unquote "$_dotenv_value"; do
                if ! IFS= read -r _dotenv_next && [ -z "$_dotenv_next" ]; then
                    _dotenv_value=''
                    break
                fi
                _dotenv_no=$((_dotenv_no + 1))
                _dotenv_value+=$'\n'"${_dotenv_next%$'\r'}"
                _dotenv_next=''
            done
            if [ -z "$_dotenv_value" ]; then
                # 閉じ引用符がないまま終わった。途中の行を別の変数として読まないよう、この値ごと捨てる
                echo "⚠️  $1: ${_dotenv_key} の引用符が閉じていないため読み飛ばします" >&2
                continue
            fi
            _dotenv_value=$_dotenv_out
        elif [[ $_dotenv_raw =~ ^[[:space:]]+# ]]; then
            _dotenv_value=''
        else
            # 引用符なしの値は、空白に続く # 以降をコメントとして捨てる
            _dotenv_value=$(_dotenv_trim "${_dotenv_value%%[[:space:]]#*}")
        fi

        export "$_dotenv_key=$_dotenv_value"
    done < "$1"
}
