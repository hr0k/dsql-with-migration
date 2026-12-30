"""dsql_migrate のテスト用の偽の DSQL

dsql_migrate が流す SQL だけを解釈する、メモリ上の小さな DB。次の DSQL の決まりを再現する。

- 書き込みはコミットしたときだけ反映し、ロールバックで捨てる
- DDL（CREATE / ALTER / DROP）は、そのトランザクションでただ 1 つの文でなければならない
  （DDL と DML・読み出しを混ぜたり、DDL を 2 つ入れたりすると、コミットで失敗する）
- OCC 競合（SQLSTATE OC000）を、指定した文やコミットで起こせる

マイグレーションのファイルの文（上のどれでもない文）は `user_statements` に記録し、
`on_user_statement` で失敗させたり、非同期ジョブの job_id を返させたりできる。
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field

import psycopg
import pytest


class OccError(psycopg.Error):
    sqlstate = "OC000"


class FakeSqlError(psycopg.errors.SyntaxError):
    """マイグレーションの文の失敗（リトライしない）"""


class DsqlRuleViolationError(AssertionError):
    pass


@dataclass
class Col:
    name: str


@dataclass
class Txn:
    kinds: list[str] = field(default_factory=list)
    effects: list[Callable[[], None]] = field(default_factory=list)


def _kind(sql: str) -> str:
    head = sql.lstrip().split(None, 1)[0].upper()
    if head in {"CREATE", "ALTER", "DROP"}:
        return "ddl"
    if head in {"INSERT", "UPDATE", "DELETE"}:
        return "dml"
    return "read"


def _norm(sql: str) -> str:
    return " ".join(sql.split())


class FakeCursor:
    def __init__(self, db: "FakeDsql"):
        self.db = db
        self.description = None
        self.rowcount = -1
        self._rows: list[tuple] = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=()):
        self.description = None
        self.rowcount = -1
        self._rows = []
        self.db.execute(self, sql, tuple(params or ()))

    def fetchone(self):
        return self._rows.pop(0) if self._rows else None

    def fetchall(self):
        rows, self._rows = self._rows, []
        return rows


class FakeDsql:
    """偽の DSQL。テストからは `conn`（接続）として渡す"""

    def __init__(self):
        self.tables: dict[str, set[str]] = {}
        self.migrations: dict[str, dict] = {}  # schema_migrations の行
        self.lock: dict | None = None  # schema_migrations_lock の行
        self.now = 0  # 秒（DB の now()）
        self.jobs: dict[str, str] = {}  # job_id → sys.jobs の status
        self.wait_results: dict[str, list[bool]] = {}  # job_id → CALL sys.wait_for_job の戻り値を順に
        self.wait_calls: list[str] = []
        self.user_statements: list[str] = []  # コミットされたマイグレーションの文
        self.on_user_statement: Callable[[str], str | None] | None = None
        self.occ_on_commit = 0  # 次のコミットから何回 OCC で失敗させるか
        self.log: list[tuple] = []  # ("execute", sql) / ("commit",) / ("rollback",)
        self.closed = False
        self._txn = Txn()

    # --- 接続のふり ---
    def cursor(self):
        return FakeCursor(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.closed = True
        return False

    def commit(self):
        self.log.append(("commit",))
        txn, self._txn = self._txn, Txn()
        if "ddl" in txn.kinds and len(txn.kinds) > 1:
            raise DsqlRuleViolationError(f"DDL を含むトランザクションに複数の文: {txn.kinds}")
        if self.occ_on_commit:
            self.occ_on_commit -= 1
            raise OccError("change conflicts with another transaction (OC000)")
        for effect in txn.effects:
            effect()

    def rollback(self):
        self.log.append(("rollback",))
        self._txn = Txn()

    # --- SQL ---
    def add_legacy_table(self, rows: dict[str, dict] | None = None):
        """以前の実装が作った schema_migrations（statements_applied がない）を置く"""
        self.tables["schema_migrations"] = {
            "version",
            "filename",
            "checksum",
            "status",
            "executed_at",
            "execution_time_ms",
            "error_message",
            "created_at",
        }
        for version, row in (rows or {}).items():
            self.migrations[version] = {"statements_applied": None, "error_message": None, **row}

    def execute(self, cursor: FakeCursor, sql: str, params: tuple):  # noqa: PLR0912, PLR0915  # 偽の DB の SQL の振り分け
        self.log.append(("execute", sql))
        self._txn.kinds.append(_kind(sql))
        s = _norm(sql)
        effects = self._txn.effects

        if s.startswith("SELECT EXISTS ( SELECT 1 FROM information_schema.tables"):
            cursor._rows = [(params[0] in self.tables,)]
        elif s.startswith("SELECT EXISTS ( SELECT 1 FROM information_schema.columns"):
            cursor._rows = [(params[1] in self.tables.get(params[0], set()),)]
        elif s.startswith("CREATE TABLE IF NOT EXISTS schema_migrations_lock"):
            effects.append(lambda: self.tables.setdefault("schema_migrations_lock", {"id"}))
        elif s.startswith("CREATE TABLE IF NOT EXISTS schema_migrations ("):
            columns = set(re.findall(r"(\w+) (?:VARCHAR|TIMESTAMP|INTEGER|TEXT)", s))
            effects.append(lambda: self.tables.setdefault("schema_migrations", columns))
        elif s == "ALTER TABLE schema_migrations ADD COLUMN statements_applied INTEGER":
            effects.append(lambda: self.tables["schema_migrations"].add("statements_applied"))
        elif s.startswith("SELECT version, filename, checksum, status,"):
            with_progress = "statements_applied" in s
            cursor._rows = [
                (
                    v,
                    r["filename"],
                    r["checksum"],
                    r["status"],
                    r["statements_applied"] if with_progress else None,
                    r.get("executed_at"),
                    r.get("error_message"),
                )
                for v, r in self.migrations.items()
            ]
        elif s.startswith("INSERT INTO schema_migrations "):
            version, filename, checksum, status, executed_at, _created, applied = params
            assert "statements_applied" in self.tables["schema_migrations"]

            def upsert():
                row = self.migrations.setdefault(version, {})
                row.update(
                    filename=filename,
                    checksum=checksum,
                    status=status,
                    executed_at=executed_at,
                    error_message=None,
                    statements_applied=applied,
                )

            effects.append(upsert)
        elif s.startswith("UPDATE schema_migrations SET statements_applied"):
            n, version = params
            effects.append(lambda: self.migrations[version].update(statements_applied=n))
        elif s.startswith("UPDATE schema_migrations SET status"):
            status, _ms, *rest = params
            error = rest[0] if len(rest) == 2 else None
            version = rest[-1]
            effects.append(lambda: self.migrations[version].update(status=status, error_message=error))
        elif s.startswith("SELECT owner, expires_at < now() FROM schema_migrations_lock"):
            if self.lock:
                cursor._rows = [(self.lock["owner"], self.lock["expires_at"] < self.now)]
        elif s.startswith("INSERT INTO schema_migrations_lock"):
            _id, owner, ttl = params

            def insert():
                if self.lock is not None:
                    raise psycopg.errors.UniqueViolation("duplicate key")
                self.lock = {"owner": owner, "expires_at": self.now + ttl}

            effects.append(insert)
        elif s.startswith("UPDATE schema_migrations_lock SET owner"):
            owner, ttl, _id = params
            effects.append(lambda: self.lock.update(owner=owner, expires_at=self.now + ttl))
        elif s.startswith("UPDATE schema_migrations_lock SET expires_at"):
            ttl, _id, owner = params
            held = self.lock is not None and self.lock["owner"] == owner
            cursor.rowcount = 1 if held else 0
            if held:
                effects.append(lambda: self.lock.update(expires_at=self.now + ttl))
        elif s.startswith("DELETE FROM schema_migrations_lock"):
            _id, owner = params
            if self.lock is not None and self.lock["owner"] == owner:
                effects.append(lambda: setattr(self, "lock", None))
        elif s.startswith("CALL sys.wait_for_job"):
            job_id = params[0]
            self.wait_calls.append(job_id)
            results = self.wait_results.get(job_id) or [True]
            result = results.pop(0) if len(results) > 1 else results[0]
            if isinstance(result, Exception):
                raise result
            cursor._rows = [(result,)]
        elif s.startswith("SELECT status, details FROM sys.jobs"):
            status = self.jobs.get(params[0])
            cursor._rows = [(status, "details of job")] if status else []
        else:
            job_id = self.on_user_statement(sql) if self.on_user_statement else None
            if job_id:
                cursor.description = [Col("job_id")]
                cursor._rows = [(job_id,)]
            effects.append(lambda: self.user_statements.append(sql))


@pytest.fixture
def db():
    return FakeDsql()


@pytest.fixture(autouse=True)
def _no_sleep(mocker):
    """やり直しの待ち時間をなくす"""
    mocker.patch("dsql_migrate.runner.time.sleep")
    return mocker.patch("dsql_migrate.db.time.sleep")


@pytest.fixture
def migrations_dir(tmp_path):
    d = tmp_path / "migrations"
    d.mkdir()
    return d


@pytest.fixture
def write(migrations_dir):
    def _write(filename: str, sql: str):
        path = migrations_dir / filename
        path.write_text(sql, encoding="utf-8")
        return path

    return _write
