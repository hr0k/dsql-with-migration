"""AWS Emulator 上の DSQL クラスタに対して、リポジトリのマイグレーションを実行する試験用ドライバー。

GitHub Actions の試験ジョブ（.github/workflows/emulator.yml）から呼ぶ。アプリのコードは変更せず、
接続先の切り替えは環境変数と、このドライバー内の接続関数の差し替えで行う。

- DSQL_CLUSTER_ENDPOINT: エミュレーターが返すクラスタの endpoint（127.0.0.1）
- PGPORT: エミュレーターがクラスタに割り当てた待ち受けポート（アプリは 5432 前提でポートを渡さないため、
  libpq の環境変数で渡す）
- PGSSLROOTCERT: エミュレーターの ca.pem（sslmode=require でもルート証明書があれば検証される）

エミュレーター限定で、アプリが使う aurora-dsql-python-connector の connect を psycopg の直接接続に差し替える。
コネクタは ".dsql" を含まない host をクラスタ ID とみなして <host>.dsql.<region>.on.aws に組み立て直し、
その名前で IAM トークンに署名するため、エミュレーター（127.0.0.1）には接続できない。

--client-cursor を付けると、psycopg の ClientCursor（パラメータを SQL に埋め込んで
simple query protocol で送る）に切り替える。エミュレーターが extended query protocol を
受け付けない制約（aws/aws-emulator#698）を避けるための、試験ハーネス限定の回避策。
"""

import argparse
import json
import logging
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
MIGRATION_DIR = REPO_ROOT / "src" / "functions" / "infra" / "db_migration"
LAYER_DIR = REPO_ROOT / "src" / "layers" / "common"

REQUIRED_ENV = ("DSQL_CLUSTER_ENDPOINT", "PGPORT", "PGSSLROOTCERT", "AWS_REGION")


def _use_emulator_connect(client_cursor: bool) -> None:
    """コネクタの connect を、エミュレーターへの直接接続に差し替える（試験ハーネス限定）

    引数はアプリ（dsql_client.get_dsql_connection）が渡すものをそのまま使い、host に対して署名した
    IAM トークンをパスワードにする。ポートとルート証明書は libpq の PGPORT / PGSSLROOTCERT が使われる。
    """
    import aurora_dsql_psycopg  # noqa: PLC0415
    import boto3  # noqa: PLC0415
    import psycopg  # noqa: PLC0415

    def connect(*, host, region, token_duration_secs, **kwargs):
        client = boto3.client("dsql", region_name=region)
        token = client.generate_db_connect_admin_auth_token(host, region, token_duration_secs)
        if client_cursor:
            kwargs["cursor_factory"] = psycopg.ClientCursor
        return psycopg.connect(host=host, password=token, **kwargs)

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

    _use_emulator_connect(args.client_cursor)
    # dsql_migrate は標準の logging に出す。どの文まで流れたかを試験のログに残す
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")

    from modules.orchestrator import run_migrations  # noqa: PLC0415

    result = run_migrations()
    print(json.dumps(result, ensure_ascii=False))  # noqa: T201
    return 0


if __name__ == "__main__":
    sys.exit(main())
