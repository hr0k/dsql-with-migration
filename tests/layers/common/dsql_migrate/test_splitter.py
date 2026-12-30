"""SQL を文に分ける字句解析のテスト

分け方を誤ると、文の途中が別の文として DB に送られたり、文がつながって DDL が 2 つ同じトランザクションに入ったりする。
"""

import pytest

from dsql_migrate.splitter import SplitError, split_statements


def test_splits_on_semicolons_and_drops_leading_comments():
    sql = "-- ユーザー\nCREATE TABLE a (id INT);\n\n/* 索引 */\nCREATE INDEX ASYNC i ON a (id);\n"

    assert split_statements(sql) == ["CREATE TABLE a (id INT)", "CREATE INDEX ASYNC i ON a (id)"]


def test_last_statement_without_semicolon_and_trailing_comment():
    assert split_statements("SELECT 1;\nSELECT 2\n-- おわり\n") == ["SELECT 1", "SELECT 2"]


def test_empty_and_comment_only_statements_are_dropped():
    assert split_statements(";;\n-- メモ;\n/* ; */ ;\n  ;") == []


@pytest.mark.parametrize(
    ("sql", "expected"),
    [
        # 文字列の中の ; と、'' のエスケープ
        ("INSERT INTO t VALUES ('a;b', 'it''s;');SELECT 1", ["INSERT INTO t VALUES ('a;b', 'it''s;')", "SELECT 1"]),
        # E'' の中の \' は文字列を閉じない
        ("SELECT E'a\\';b';SELECT 2", ["SELECT E'a\\';b'", "SELECT 2"]),
        # E で終わる識別子の後ろの '' は普通の文字列（\ でエスケープしない）
        ("SELECT name' \\';SELECT 3", ["SELECT name' \\'", "SELECT 3"]),
        # 引用符つき識別子の中の ; と ""
        ('CREATE TABLE "a;""b" (id INT);SELECT 1', ['CREATE TABLE "a;""b" (id INT)', "SELECT 1"]),
        # 行の途中のコメントの中の ;（コメントは文に残るが、そこで切らない）
        (
            "CREATE TABLE a (\n id INT -- 番号; 主キー\n);SELECT 1",
            ["CREATE TABLE a (\n id INT -- 番号; 主キー\n)", "SELECT 1"],
        ),
        # 入れ子のブロックコメント
        ("SELECT /* a /* b; */ c; */ 1;SELECT 2", ["SELECT /* a /* b; */ c; */ 1", "SELECT 2"]),
        # ドル引用（タグなし・タグつき。タグつきの中の $$ では閉じない）
        (
            "CREATE FUNCTION f() RETURNS int AS $$ SELECT 1; $$ LANGUAGE sql;SELECT 1",
            ["CREATE FUNCTION f() RETURNS int AS $$ SELECT 1; $$ LANGUAGE sql", "SELECT 1"],
        ),
        (
            "DO $body$ BEGIN PERFORM '$$;'; END $body$;SELECT 1",
            ["DO $body$ BEGIN PERFORM '$$;'; END $body$", "SELECT 1"],
        ),
        # $1 はパラメータで、ドル引用ではない
        ("PREPARE p AS SELECT $1;SELECT 2", ["PREPARE p AS SELECT $1", "SELECT 2"]),
        # 識別子の中の $ はドル引用の始まりではない
        ("SELECT a$b$c;SELECT 2", ["SELECT a$b$c", "SELECT 2"]),
    ],
)
def test_does_not_split_inside_quotes_comments_or_dollar_quotes(sql, expected):
    assert split_statements(sql) == expected


@pytest.mark.parametrize(
    ("sql", "message"),
    [
        ("SELECT 'abc;\nSELECT 1;", "1 行目の文字列"),
        ('SELECT 1;\nSELECT "abc', "2 行目の識別子"),
        ("SELECT 1;\n/* 閉じない", "2 行目のブロックコメント"),
        ("SELECT $tag$ abc $$;", "1 行目のドル引用（$tag$）"),
    ],
)
def test_unterminated_raises_with_line(sql, message):
    """閉じていないものを黙って 1 文にしない（後ろの文がすべて 1 つにつながってしまう）"""
    with pytest.raises(SplitError, match=message.replace("$", r"\$").replace("(", r"\(")):
        split_statements(sql)
