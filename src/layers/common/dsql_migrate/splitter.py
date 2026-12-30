"""マイグレーションファイルを SQL 文に分ける字句解析

DSQL は 1 トランザクションに DDL を 1 つしか入れられないため、ファイルを文に分けて 1 文ずつ流す。
`;` で単純に分けると、文字列やコメントの中の `;` でも切れてしまうので、次の中では区切らない。

- 文字列 `'...'`（`''` はエスケープ）、`E'...'`（`\\'` もエスケープ）
- 引用符つき識別子 `"..."`（`""` はエスケープ）
- 行コメント `-- ...`、ブロックコメント `/* ... */`（入れ子も可）
- ドル引用 `$$...$$`、`$tag$...$tag$`

空の文と、コメントだけの文は捨てる。文の前にあるコメントと空白は文に含めない。
"""

import re

_DOLLAR_TAG = re.compile(r"\$([A-Za-z_][A-Za-z0-9_]*)?\$")


class SplitError(ValueError):
    """閉じていない文字列・コメント・ドル引用があり、文に分けられない"""


def _line_of(sql: str, pos: int) -> int:
    return sql.count("\n", 0, pos) + 1


def _is_ident_char(ch: str) -> bool:
    return ch.isalnum() or ch in "_$"


def _skip_quoted(sql: str, start: int, quote: str, *, backslash: bool) -> int:
    """引用の開始位置 start から読み、閉じ引用符の次の位置を返す"""
    i = start + 1
    n = len(sql)
    while i < n:
        ch = sql[i]
        if backslash and ch == "\\":
            i += 2
            continue
        if ch == quote:
            if i + 1 < n and sql[i + 1] == quote:
                i += 2
                continue
            return i + 1
        i += 1
    kind = "識別子" if quote == '"' else "文字列"
    raise SplitError(f"{_line_of(sql, start)} 行目の{kind}が閉じていません")


def _skip_block_comment(sql: str, start: int) -> int:
    depth = 0
    i = start
    n = len(sql)
    while i < n:
        if sql.startswith("/*", i):
            depth += 1
            i += 2
        elif sql.startswith("*/", i):
            depth -= 1
            i += 2
            if depth == 0:
                return i
        else:
            i += 1
    raise SplitError(f"{_line_of(sql, start)} 行目のブロックコメントが閉じていません")


def split_statements(sql: str) -> list[str]:
    """SQL を文に分ける（末尾の `;` は含めない）

    Raises
    ------
    SplitError
        文字列・識別子・コメント・ドル引用が閉じていない
    """
    statements: list[str] = []
    n = len(sql)
    i = 0
    stmt_start: int | None = None  # 今の文で最初の意味のある文字の位置
    stmt_end = 0  # 今の文で最後の意味のある文字の次の位置（後ろのコメントを含めないため）

    def finish() -> None:
        nonlocal stmt_start
        if stmt_start is not None:
            statements.append(sql[stmt_start:stmt_end])
        stmt_start = None

    while i < n:
        ch = sql[i]
        if ch == ";":
            finish()
            i += 1
            continue
        if ch.isspace():
            i += 1
            continue
        if sql.startswith("--", i):
            newline = sql.find("\n", i)
            i = n if newline == -1 else newline + 1
            continue
        if sql.startswith("/*", i):
            i = _skip_block_comment(sql, i)
            continue

        if stmt_start is None:
            stmt_start = i

        if ch == "'":
            # E'...' はバックスラッシュでエスケープできる（直前の E が識別子の一部でないときだけ）
            backslash = i > 0 and sql[i - 1] in "eE" and (i < 2 or not _is_ident_char(sql[i - 2]))  # noqa: PLR2004
            i = _skip_quoted(sql, i, "'", backslash=backslash)
        elif ch == '"':
            i = _skip_quoted(sql, i, '"', backslash=False)
        elif ch == "$" and (i == 0 or not _is_ident_char(sql[i - 1])):
            match = _DOLLAR_TAG.match(sql, i)
            if match is None:
                # $1 などのパラメータ
                i += 1
                stmt_end = i
                continue
            tag = match.group(0)
            close = sql.find(tag, match.end())
            if close == -1:
                raise SplitError(f"{_line_of(sql, i)} 行目のドル引用（{tag}）が閉じていません")
            i = close + len(tag)
        else:
            i += 1
        stmt_end = i

    finish()
    return statements
