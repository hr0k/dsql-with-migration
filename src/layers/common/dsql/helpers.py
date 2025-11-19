"""DSQL操作ヘルパー関数"""

from dsql.dsql_client import get_dsql_connection


def table_exists(table_name: str) -> bool:
    """テーブルが存在するか確認

    Parameters
    ----------
    table_name : str
        テーブル名

    Returns
    -------
    bool
        テーブルが存在する場合True
    """

    query = """
        SELECT EXISTS (
            SELECT FROM information_schema.tables
            WHERE table_name = %s
        )
    """
    with get_dsql_connection() as conn, conn.cursor() as cursor:
        cursor.execute(query, (table_name,))
        return cursor.fetchone()[0]


def column_exists(table_name: str, column_name: str) -> bool:
    """カラムが存在するか確認

    Parameters
    ----------
    table_name : str
        テーブル名
    column_name : str
        カラム名

    Returns
    -------
    bool
        カラムが存在する場合True
    """

    query = """
        SELECT EXISTS (
            SELECT FROM information_schema.columns
            WHERE table_name = %s AND column_name = %s
        )
    """
    with get_dsql_connection() as conn, conn.cursor() as cursor:
        cursor.execute(query, (table_name, column_name))
        return cursor.fetchone()[0]


def get_table_list(schema: str = "public") -> list[str]:
    """スキーマ内のテーブル一覧を取得

    Parameters
    ----------
    schema : str, default="public"
        スキーマ名

    Returns
    -------
    list[str]
        テーブル名のリスト
    """

    query = """
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema = %s AND table_type = 'BASE TABLE'
        ORDER BY table_name
    """
    with get_dsql_connection() as conn, conn.cursor() as cursor:
        cursor.execute(query, (schema,))
        return [row[0] for row in cursor.fetchall()]


def get_column_list(table_name: str) -> list[dict]:
    """テーブルのカラム情報を取得

    Parameters
    ----------
    table_name : str
        テーブル名

    Returns
    -------
    list[dict]
        カラム情報のリスト
        各要素: {"name": str, "type": str, "nullable": bool, "default": str}
    """

    query = """
        SELECT
            column_name,
            data_type,
            is_nullable,
            column_default
        FROM information_schema.columns
        WHERE table_name = %s
        ORDER BY ordinal_position
    """
    with get_dsql_connection() as conn, conn.cursor() as cursor:
        cursor.execute(query, (table_name,))
        return [
            {
                "name": row[0],
                "type": row[1],
                "nullable": row[2] == "YES",
                "default": row[3],
            }
            for row in cursor.fetchall()
        ]


def truncate_table(table_name: str) -> None:
    """テーブルのデータを削除（TRUNCATE）

    Parameters
    ----------
    table_name : str
        テーブル名
    """
    # SQL injection 防止のため、テーブル名を検証
    if not table_name.replace("_", "").isalnum():
        raise ValueError(f"Invalid table name: {table_name}")

    query = f"TRUNCATE TABLE {table_name}"
    with get_dsql_connection() as conn, conn.cursor() as cursor:
        cursor.execute(query)
        conn.commit()


def count_rows(table_name: str, where_clause: str | None = None, params: tuple | None = None) -> int:
    """テーブルの行数をカウント

    Parameters
    ----------
    table_name : str
        テーブル名
    where_clause : str, optional
        WHERE句（例: "status = %s"）
    params : tuple, optional
        WHERE句のパラメータ

    Returns
    -------
    int
        行数
    """
    # SQL injection 防止のため、テーブル名を検証
    if not table_name.replace("_", "").isalnum():
        raise ValueError(f"Invalid table name: {table_name}")

    # where_clause使用時はparamsを必須化
    if where_clause and params is None:
        raise ValueError("params must be provided when where_clause is used")

    query = f"SELECT COUNT(*) FROM {table_name}"
    if where_clause:
        query += f" WHERE {where_clause}"

    with get_dsql_connection() as conn, conn.cursor() as cursor:
        if params:
            cursor.execute(query, params)
        else:
            cursor.execute(query)
        return cursor.fetchone()[0]


def batch_insert(table_name: str, columns: list[str], values: list[tuple], batch_size: int = 100) -> int:
    """バッチINSERT（大量データの効率的な挿入）

    Parameters
    ----------
    table_name : str
        テーブル名
    columns : list[str]
        カラム名のリスト
    values : list[tuple]
        挿入する値のリスト（各要素はタプル）
    batch_size : int, default=100
        1バッチあたりの行数

    Returns
    -------
    int
        挿入された総行数
    """
    # SQL injection 防止のため、テーブル名とカラム名を検証
    if not table_name.replace("_", "").isalnum():
        raise ValueError(f"Invalid table name: {table_name}")
    for col in columns:
        if not col.replace("_", "").isalnum():
            raise ValueError(f"Invalid column name: {col}")

    total_inserted = 0
    placeholders = ", ".join(["%s"] * len(columns))
    column_names = ", ".join(columns)
    query = f"INSERT INTO {table_name} ({column_names}) VALUES ({placeholders})"

    with get_dsql_connection() as conn, conn.cursor() as cursor:
        for i in range(0, len(values), batch_size):
            batch = values[i : i + batch_size]
            for row in batch:
                cursor.execute(query, row)
            conn.commit()
            total_inserted += len(batch)

    return total_inserted
