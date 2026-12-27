"""AWS Emulator 上の DSQL クラスタに対して、リポジトリのマイグレーションを実行する試験用ドライバー。

GitHub Actions の試験ジョブ（.github/workflows/emulator.yml）から呼ぶ。アプリのコードは変更せず、
接続先の切り替えは環境変数で行う（接続はアプリと同じ aurora-dsql-python-connector を通す）。

- DSQL_CLUSTER_ENDPOINT: エミュレーターが返すクラスタの endpoint（127.0.0.1）
- PGPORT: エミュレーターがクラスタに割り当てた待ち受けポート（アプリは 5432 前提でポートを渡さないため、
  libpq の環境変数で渡す）
- PGSSLROOTCERT: エミュレーターの ca.pem（sslmode=require でもルート証明書があれば検証される）
- PGHOSTADDR: このドライバーが 127.0.0.1 を設定する（エミュレーター限定）。コネクタは ".dsql" を含まない
  host をクラスタ ID とみなして <host>.dsql.<region>.on.aws に組み立て直すため、libpq の hostaddr で
  実際の接続先を上書きする（名前解決は行われない）

--client-cursor を付けると、psycopg の ClientCursor（パラメータを SQL に埋め込んで
simple query protocol で送る）に切り替える。エミュレーターが extended query protocol を
受け付けない制約（aws/aws-emulator#698）を避けるための、試験ハーネス限定の回避策。
"""

import argparse
import json
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
MIGRATION_DIR = REPO_ROOT / "src" / "functions" / "infra" / "db_migration"
LAYER_DIR = REPO_ROOT / "src" / "layers" / "common"

REQUIRED_ENV = ("DSQL_CLUSTER_ENDPOINT", "PGPORT", "PGSSLROOTCERT", "AWS_REGION")


def _use_client_cursor() -> None:
    """コネクタの connect に ClientCursor を差し込む（試験ハーネス限定）

    コネクタは psycopg.connect を経由せず psycopg.Connection.connect を呼ぶため、コネクタ側を差し替える。
    """
    import aurora_dsql_psycopg  # noqa: PLC0415
    import psycopg  # noqa: PLC0415

    original_connect = aurora_dsql_psycopg.connect

    def connect(*args, **kwargs):
        kwargs.setdefault("cursor_factory", psycopg.ClientCursor)
        return original_connect(*args, **kwargs)

    aurora_dsql_psycopg.connect = connect


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--client-cursor",
        action="store_true",
        help="psycopg の ClientCursor（simple query protocol）を使う",
    )
    args = parser.parse_args()

    missing = [name for name in REQUIRED_ENV if not os.environ.get(name)]
    if missing:
        print(f"missing environment variables: {', '.join(missing)}", file=sys.stderr)  # noqa: T201
        return 2

    # Lambda と同じ import 解決にする（db_migration 直下の settings / modules と、Layer の dsql）
    sys.path[:0] = [str(MIGRATION_DIR), str(LAYER_DIR)]

    # エミュレーター限定: 接続先をループバックに固定する（理由はモジュールの docstring を参照）
    os.environ["PGHOSTADDR"] = "127.0.0.1"

    if args.client_cursor:
        _use_client_cursor()

    from modules.orchestrator import run_migrations  # noqa: PLC0415

    result = run_migrations()
    print(json.dumps(result, ensure_ascii=False))  # noqa: T201
    return 0


if __name__ == "__main__":
    sys.exit(main())
