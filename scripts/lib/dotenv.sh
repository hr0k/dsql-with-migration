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

# 変数名は .env 側のキーと衝突しないよう _dotenv_ を付ける
load_dotenv() {
    local _dotenv_line _dotenv_key _dotenv_raw _dotenv_value _dotenv_quote _dotenv_rest _dotenv_no=0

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

        _dotenv_raw=${_dotenv_line#*=}
        _dotenv_value=$(_dotenv_trim "$_dotenv_raw")
        _dotenv_quote=${_dotenv_value:0:1}

        if [[ $_dotenv_quote == [\"\'] && ${_dotenv_value:1} == *"$_dotenv_quote"* ]]; then
            _dotenv_rest=${_dotenv_value:1}
            if [[ ${_dotenv_rest#*"$_dotenv_quote"} =~ ^([[:space:]]+#.*)?$ ]]; then
                # "値" または "値" # コメント
                _dotenv_value=${_dotenv_rest%%"$_dotenv_quote"*}
            elif [[ $_dotenv_value == *"$_dotenv_quote" ]]; then
                _dotenv_value=${_dotenv_rest%"$_dotenv_quote"}
            fi
        elif [[ $_dotenv_raw =~ ^[[:space:]]+# ]]; then
            _dotenv_value=''
        else
            # 引用符なしの値は、空白に続く # 以降をコメントとして捨てる
            _dotenv_value=$(_dotenv_trim "${_dotenv_value%%[[:space:]]#*}")
        fi

        export "$_dotenv_key=$_dotenv_value"
    done < "$1"
}
