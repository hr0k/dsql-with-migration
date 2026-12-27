# shellcheck shell=bash
# .env を mise に近い形で読み込む。source せず、値は評価しない（$VAR や $(...) は文字列のまま）。
# 複数行の値には対応しない。
# 使い方: . scripts/lib/dotenv.sh && load_dotenv .env

_dotenv_trim() {
    local s=$1
    s=${s#"${s%%[![:space:]]*}"}
    s=${s%"${s##*[![:space:]]}"}
    printf '%s' "$s"
}

# 引用符で始まる値を 1 文字ずつ読み、閉じ引用符までを _dotenv_out に入れる。
# ダブルクォート内は \" \\ \$ \n \t \r を解釈し（mise と同じ）、それ以外の \x はそのまま残す。
# シングルクォート内はエスケープなし。閉じ引用符がない場合は 1 を返す（呼び出し側で引用符なしとして扱う）。
_dotenv_unquote() {
    local s=$1 q=${1:0:1} i=1 c n
    _dotenv_out=''
    while (( i < ${#s} )); do
        c=${s:i:1}
        if [[ $q == '"' && $c == "\\" ]] && (( i + 1 < ${#s} )); then
            n=${s:i+1:1}
            case $n in
                '"' | "\\" | '$') _dotenv_out+=$n ;;
                n) _dotenv_out+=$'\n' ;;
                t) _dotenv_out+=$'\t' ;;
                r) _dotenv_out+=$'\r' ;;
                *) _dotenv_out+="\\$n" ;;
            esac
            i=$((i + 2))
            continue
        fi
        if [[ $c == "$q" ]]; then
            # 閉じ引用符の直後に空白なしで続く文字は値の続き（mise と同じ）。空白に続く # 以降はコメント
            local rest=${s:i+1}
            rest=${rest%%[[:space:]]#*}
            _dotenv_out+=$(_dotenv_trim "$rest")
            return 0
        fi
        _dotenv_out+=$c
        i=$((i + 1))
    done
    return 1
}

# 変数名は .env 側のキーと衝突しないよう _dotenv_ を付ける
load_dotenv() {
    local _dotenv_line _dotenv_key _dotenv_raw _dotenv_value _dotenv_quote _dotenv_no=0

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

        _dotenv_raw=${_dotenv_line#*=}
        _dotenv_value=$(_dotenv_trim "$_dotenv_raw")
        _dotenv_quote=${_dotenv_value:0:1}

        if [[ $_dotenv_quote == [\"\'] ]] && _dotenv_unquote "$_dotenv_value"; then
            # "値" / '値'、および後ろに続く # コメント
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
