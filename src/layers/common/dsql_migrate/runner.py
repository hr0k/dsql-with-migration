"""マイグレーションの適用・計画・状態の一覧

1 文ずつ別のトランザクションで流し、文が終わるたびに「何文目まで流したか」を別のトランザクションで記録する。
途中で失敗したら、次の実行はその文から続ける。
"""

import logging
import time
from dataclasses import dataclass, field
from pathlib import Path

import psycopg

from dsql.utils import mask_sensitive_info
from dsql_migrate import lock as lock_module
from dsql_migrate import state
from dsql_migrate.db import run_in_transaction
from dsql_migrate.errors import MigrationError
from dsql_migrate.files import Migration, discover
from dsql_migrate.splitter import SplitError

logger = logging.getLogger(__name__)

JOB_WAIT_TIMEOUT_SECONDS = 3600
# 待ち直すまでの間隔（sys.wait_for_job がすぐ戻ったときに DB へ詰めて問い合わせないため）
JOB_RETRY_INITIAL_SECONDS = 1.0
JOB_RETRY_MAX_SECONDS = 30.0

# sys.jobs の status（https://docs.aws.amazon.com/aurora-dsql/latest/userguide/working-with-create-index-async.html）
_JOB_RUNNING = ("submitted", "processing")
_JOB_COMPLETED = "completed"
_JOB_FAILED = "failed"


@dataclass(frozen=True)
class PlanItem:
    """これから流すマイグレーション 1 つ"""

    migration: Migration
    start_at: int  # この文から流す（0 始まり。途中まで流したものの続き）
    reason: str
    out_of_order: bool = False


@dataclass
class ApplyResult:
    applied: list[str] = field(default_factory=list)
    skipped: int = 0
    total: int = 0


@dataclass(frozen=True)
class StatusRow:
    version: str
    filename: str
    state: str  # applied / pending / failed / in_progress / modified / missing_file
    progress: str = ""
    executed_at: object = None
    error_message: str | None = None

    @property
    def ok(self) -> bool:
        return self.state == "applied"


def _statements(migration: Migration) -> list[str]:
    try:
        return migration.statements
    except SplitError as e:
        raise MigrationError(f"{migration.filename}: {e}") from e


def plan(migrations: list[Migration], records: dict[str, state.Record]) -> list[PlanItem]:
    """記録とファイルを比べて、流すものを決める（前方のみの決まりに反していれば MigrationError）"""
    applied_versions = [v for v, r in records.items() if r.status == state.STATUS_SUCCESS]
    highest_applied = max(applied_versions, default=None)
    items: list[PlanItem] = []
    for m in migrations:
        record = records.get(m.version)
        if record is None:
            start_at, reason = 0, "未適用"
        elif record.status == state.STATUS_SUCCESS:
            if record.checksum != m.checksum:
                raise MigrationError(
                    f"{m.filename} は適用した後に書き換えられています。適用済みのファイルは戻して、"
                    "直したい内容は新しいファイルで足してください（前方のみ）"
                )
            continue
        elif record.checksum == m.checksum:
            start_at = record.statements_applied
            reason = f"前回 {record.status} のため {start_at + 1} 文目から続ける"
        elif record.statements_applied == 0:
            start_at, reason = 0, f"前回 {record.status}（1 文も流していない）で書き換えられたため、最初から流す"
        else:
            raise MigrationError(
                f"{m.filename} は {record.statements_applied} 文目まで流した後に書き換えられています。"
                "流した文は戻らないので、ファイルは戻し、直す内容は新しいファイルで足してください（前方のみ）"
            )
        _statements(m)  # 流す前に、文に分けられないファイルを見つける
        out_of_order = highest_applied is not None and m.version < highest_applied
        items.append(PlanItem(migration=m, start_at=start_at, reason=reason, out_of_order=out_of_order))
    return items


def _execute(cursor, statement: str) -> str | None:
    """文を流し、非同期ジョブ（CREATE INDEX ASYNC など）なら返ってきた job_id を返す"""
    cursor.execute(statement)
    if cursor.description and any(col.name == "job_id" for col in cursor.description):
        row = cursor.fetchone()
        return row[0] if row else None
    return None


def _call_wait_for_job(cursor, job_id: str) -> bool:
    # 公式ドキュメントの書き方は CALL sys.wait_for_job('<job_id>')。終わるか失敗するまで待ち、成否を真偽値で返す
    # https://docs.aws.amazon.com/aurora-dsql/latest/userguide/working-with-create-index-async.html
    # https://docs.aws.amazon.com/aurora-dsql/latest/userguide/SECTION_program-with-dsql-dialect-for-sqlalchemy.html
    cursor.execute("CALL sys.wait_for_job(%s)", (job_id,))
    row = cursor.fetchone()
    return bool(row and row[0])


def _job_status(cursor, job_id: str) -> tuple[str | None, str | None]:
    cursor.execute("SELECT status, details FROM sys.jobs WHERE job_id = %s", (job_id,))
    row = cursor.fetchone()
    return (row[0], row[1]) if row else (None, None)


def wait_for_job(conn, job_id: str, lock, timeout_seconds: int = JOB_WAIT_TIMEOUT_SECONDS) -> None:
    """非同期ジョブの完了を待つ。失敗したら MigrationError

    sys.wait_for_job は時間切れでも戻る（ドキュメント: "until the job finishes or times out"）ので、
    成功が返らなければ sys.jobs で状態を見て、まだ動いていれば待ち直す。
    """
    deadline = time.monotonic() + timeout_seconds
    interval = JOB_RETRY_INITIAL_SECONDS
    while True:
        try:
            if run_in_transaction(conn, lambda cur: _call_wait_for_job(cur, job_id)):
                logger.info("    ジョブ %s が終わりました", job_id)
                return
        except psycopg.Error as e:
            logger.warning(
                "    sys.wait_for_job が失敗しました。sys.jobs で状態を見ます: %s", mask_sensitive_info(str(e))
            )
        status, details = run_in_transaction(conn, lambda cur: _job_status(cur, job_id))
        if status == _JOB_COMPLETED:
            return
        if status == _JOB_FAILED:
            raise MigrationError(
                f"非同期ジョブ {job_id} が失敗しました: {details}。"
                "インデックスは INVALID のまま残るので、DROP INDEX してから流し直してください"
            )
        if status not in _JOB_RUNNING:
            raise MigrationError(f"非同期ジョブ {job_id} の状態がわかりません（sys.jobs: {status}）")
        if time.monotonic() >= deadline:
            raise MigrationError(
                f"非同期ジョブ {job_id} が {timeout_seconds} 秒で終わりませんでした（{status}）。"
                "ジョブは動き続けます。sys.jobs で終わったのを確かめてから流し直してください"
                "（この文はもう一度流れるので、IF NOT EXISTS がなければ DROP INDEX してから）"
            )
        logger.info("    ジョブ %s はまだ %s です。%.0f 秒後に待ち直します", job_id, status, interval)
        lock.refresh()
        time.sleep(interval)
        interval = min(interval * 2, JOB_RETRY_MAX_SECONDS)


def _apply_one(conn, item: PlanItem, lock, job_timeout_seconds: int) -> None:
    m = item.migration
    statements = _statements(m)
    version = m.version
    run_in_transaction(conn, lambda cur: state.mark_started(cur, m, item.start_at))
    started = time.monotonic()

    def elapsed_ms() -> int:
        return int((time.monotonic() - started) * 1000)

    for index in range(item.start_at, len(statements)):
        statement = statements[index]
        logger.info("  [%d/%d] %s", index + 1, len(statements), " ".join(statement.split()[:6]))
        try:
            job_id = run_in_transaction(conn, lambda cur, s=statement: _execute(cur, s))
            if job_id:
                logger.info("    非同期ジョブ %s の完了を待ちます", job_id)
                wait_for_job(conn, job_id, lock, job_timeout_seconds)
            run_in_transaction(conn, lambda cur, n=index + 1: state.mark_progress(cur, version, n))
        except Exception as e:
            message = mask_sensitive_info(str(e))
            try:
                run_in_transaction(conn, lambda cur, msg=message: state.mark_failed(cur, version, elapsed_ms(), msg))
            except Exception as record_error:
                logger.warning("失敗の記録に失敗しました: %s", mask_sensitive_info(str(record_error)))
            raise MigrationError(f"{m.filename} の {index + 1} 文目で失敗しました: {message}") from e
        lock.refresh()

    run_in_transaction(conn, lambda cur: state.mark_succeeded(cur, version, elapsed_ms()))


def apply(
    conn,
    migrations_dir: Path,
    *,
    owner: str | None = None,
    lock_ttl_seconds: int = lock_module.LOCK_TTL_SECONDS,
    job_timeout_seconds: int = JOB_WAIT_TIMEOUT_SECONDS,
) -> ApplyResult:
    """未適用のマイグレーションを流す（ロックを取ってから）"""
    migrations = discover(migrations_dir)
    result = ApplyResult(total=len(migrations))
    with lock_module.migration_lock(conn, owner=owner, ttl_seconds=lock_ttl_seconds) as lock:
        state.ensure_table(conn)
        records = run_in_transaction(conn, state.read_records)
        items = plan(migrations, records)
        result.skipped = len(migrations) - len(items)
        if not items:
            logger.info("未適用のマイグレーションはありません（%d 件適用済み）", len(migrations))
        for item in items:
            if item.out_of_order:
                logger.warning(
                    "%s は適用済みのものより古いバージョンですが、未適用なので流します（順番どおりでないことに注意）",
                    item.migration.filename,
                )
            logger.info("▶ %s（%s）", item.migration.filename, item.reason)
            _apply_one(conn, item, lock, job_timeout_seconds)
            logger.info("✓ %s", item.migration.filename)
            result.applied.append(item.migration.filename)
    return result


def dry_run(conn, migrations_dir: Path) -> list[PlanItem]:
    """流すものを決めるだけで、何も変えない（ロックも取らず、テーブルも作らない）"""
    migrations = discover(migrations_dir)
    records = run_in_transaction(conn, state.read_records)
    return plan(migrations, records)


def status(conn, migrations_dir: Path) -> list[StatusRow]:
    """ファイルと記録を突き合わせた一覧（DB は読むだけ）"""
    migrations = discover(migrations_dir)
    records = run_in_transaction(conn, state.read_records)
    rows: list[StatusRow] = []
    for m in migrations:
        record = records.get(m.version)
        if record is None:
            rows.append(StatusRow(m.version, m.filename, "pending"))
            continue
        try:
            total = str(len(m.statements))
        except SplitError:
            total = "?"
        progress = f"{record.statements_applied}/{total}"
        if record.status == state.STATUS_SUCCESS:
            row_state = "applied" if record.checksum == m.checksum else "modified"
            progress = f"{total}/{total}"
        else:
            row_state = record.status
        rows.append(StatusRow(m.version, m.filename, row_state, progress, record.executed_at, record.error_message))
    known = {m.version for m in migrations}
    rows.extend(
        StatusRow(r.version, r.filename, "missing_file", "", r.executed_at, r.error_message)
        for v, r in sorted(records.items())
        if v not in known
    )
    return rows
