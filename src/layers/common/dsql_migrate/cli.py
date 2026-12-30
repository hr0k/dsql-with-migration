"""python -m dsql_migrate のコマンド

    status [--check]   適用済み・未適用・失敗の一覧（--check: 未適用か失敗があれば終了コード 1）
    apply [--dry-run]  未適用を流す（--dry-run: 流すものと文を出すだけ）
    new <説明>          <UTC の YYYYMMDDHHMMSS>_<説明>.sql を作る
    check-files        DB なしでファイルを検査する（重複・ファイル名・空・文に分けられない）

接続先は --endpoint / --region、なければ環境変数 DSQL_CLUSTER_ENDPOINT / AWS_REGION。
"""

import argparse
import logging
import sys
from pathlib import Path

from dsql.settings import env as dsql_env
from dsql_migrate import files, runner
from dsql_migrate.db import connect
from dsql_migrate.errors import MigrationError

logger = logging.getLogger("dsql_migrate")

# src/layers/common/dsql_migrate/cli.py → リポジトリの src/functions/infra/db_migration/migrations
DEFAULT_MIGRATIONS_DIR = Path(__file__).resolve().parents[3] / "functions" / "infra" / "db_migration" / "migrations"

EXIT_OK = 0
EXIT_PROBLEM = 1


def _out(text: str = "") -> None:
    sys.stdout.write(text + "\n")


def _build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--migrations-dir",
        type=Path,
        default=DEFAULT_MIGRATIONS_DIR,
        help="マイグレーションのディレクトリ（既定: リポジトリの db_migration/migrations）",
    )
    common.add_argument("--endpoint", help="DSQL のエンドポイント（既定: 環境変数 DSQL_CLUSTER_ENDPOINT）")
    common.add_argument("--region", help="リージョン（既定: 環境変数 AWS_REGION）")
    common.add_argument("-v", "--verbose", action="store_true", help="細かいログも出す")

    parser = argparse.ArgumentParser(prog="python -m dsql_migrate", description="Aurora DSQL のマイグレーション")
    sub = parser.add_subparsers(dest="command", required=True)
    p_status = sub.add_parser("status", parents=[common], help="適用の状態を一覧にする")
    p_status.add_argument("--check", action="store_true", help="未適用か失敗があれば終了コード 1")
    p_apply = sub.add_parser("apply", parents=[common], help="未適用のマイグレーションを流す")
    p_apply.add_argument("--dry-run", action="store_true", help="流すものと文を出すだけで、何も変えない")
    p_new = sub.add_parser("new", parents=[common], help="日時つきの新しいファイルを作る")
    p_new.add_argument("description", help="説明（英小文字・数字・_ にしてファイル名に使う）")
    sub.add_parser("check-files", parents=[common], help="DB なしでファイルを検査する")
    return parser


def _connect(args):
    endpoint = args.endpoint or dsql_env.DSQL_CLUSTER_ENDPOINT  # 環境変数か .env
    if not endpoint:
        raise MigrationError("接続先がありません。--endpoint か環境変数 DSQL_CLUSTER_ENDPOINT を指定してください")
    return connect(endpoint=endpoint, region=args.region)


def _cmd_status(args) -> int:
    with _connect(args) as conn:
        rows = runner.status(conn, args.migrations_dir)
    _out(f"{'VERSION':<16} {'STATE':<13} {'STMTS':<7} {'EXECUTED_AT':<20} FILE")
    for r in rows:
        executed = str(r.executed_at or "")[:19]
        _out(f"{r.version:<16} {r.state:<13} {r.progress:<7} {executed:<20} {r.filename}")
        if r.error_message and not r.ok:
            _out(f"{'':<16} └ {r.error_message}")
    problems = [r for r in rows if not r.ok]
    _out()
    _out(f"{len(rows) - len(problems)} 件適用済み、{len(problems)} 件が未適用または要対応")
    if args.check and problems:
        _out("--check: 未適用か失敗したマイグレーションがあります")
        return EXIT_PROBLEM
    return EXIT_OK


def _cmd_apply(args) -> int:
    with _connect(args) as conn:
        if args.dry_run:
            items = runner.dry_run(conn, args.migrations_dir)
            if not items:
                _out("未適用のマイグレーションはありません")
            for item in items:
                note = "（適用済みより古いバージョン）" if item.out_of_order else ""
                _out(f"▶ {item.migration.filename}: {item.reason}{note}")
                statements = item.migration.statements
                for i in range(item.start_at, len(statements)):
                    _out(f"  [{i + 1}/{len(statements)}] {statements[i]}")
            return EXIT_OK
        result = runner.apply(conn, args.migrations_dir)
    _out(f"{len(result.applied)} 件を適用、{result.skipped} 件は適用済み（全 {result.total} 件）")
    return EXIT_OK


def _cmd_new(args) -> int:
    path = files.new_migration(args.migrations_dir, args.description)
    _out(str(path))
    return EXIT_OK


def _cmd_check_files(args) -> int:
    problems = files.check_files(args.migrations_dir)
    for p in problems:
        _out(f"✗ {p}")
    if problems:
        return EXIT_PROBLEM
    _out(f"✓ {args.migrations_dir} に問題はありません")
    return EXIT_OK


_COMMANDS = {"status": _cmd_status, "apply": _cmd_apply, "new": _cmd_new, "check-files": _cmd_check_files}


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(message)s",
        stream=sys.stderr,
    )
    # 依存ライブラリの細かいログは出さない
    for name in ("botocore", "boto3", "urllib3", "dsql_client"):
        logging.getLogger(name).setLevel(logging.WARNING)
    try:
        return _COMMANDS[args.command](args)
    except (MigrationError, ConnectionError) as e:
        logger.error("%s", e)  # 想定内の失敗。スタックトレースは出さない
        return EXIT_PROBLEM
