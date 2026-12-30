"""マイグレーションファイルの一覧・検査・新規作成（DB には触らない）"""

import hashlib
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import cached_property
from pathlib import Path

from dsql_migrate.errors import MigrationError
from dsql_migrate.splitter import SplitError, split_statements

# 新しいファイルは日時（UTC の YYYYMMDDHHMMSS）。001〜005 の 3 桁は以前からあるファイル
FILENAME_PATTERN = re.compile(r"^(?P<version>\d{14}|\d{3})_(?P<slug>[a-z0-9]+(?:_[a-z0-9]+)*)\.sql$")
VERSION_FORMAT = "%Y%m%d%H%M%S"


@dataclass(frozen=True)
class Migration:
    """マイグレーションファイル 1 つ"""

    version: str
    filename: str
    path: Path

    @cached_property
    def content(self) -> str:
        return self.path.read_text(encoding="utf-8")

    @cached_property
    def checksum(self) -> str:
        """ファイル全体の SHA-256。適用済みの書き換えを見つけるために使う（以前の実装と同じ値）"""
        return hashlib.sha256(self.path.read_bytes()).hexdigest()

    @cached_property
    def statements(self) -> list[str]:
        return split_statements(self.content)


def version_of(filename: str) -> str:
    """ファイル名の最初の `_` より前をバージョンとする"""
    return Path(filename).name.split("_", 1)[0]


def discover(migrations_dir: Path) -> list[Migration]:
    """ディレクトリの *.sql をバージョンの文字列順に並べて返す

    001〜005 と日時形式は、文字列で並べると 005 の後ろに 2026... が来るので混在できる。

    Raises
    ------
    MigrationError
        ディレクトリがない、またはバージョンが重複している
    """
    if not migrations_dir.is_dir():
        raise MigrationError(f"マイグレーションのディレクトリがありません: {migrations_dir}")
    migrations = [
        Migration(version=version_of(path.name), filename=path.name, path=path) for path in migrations_dir.glob("*.sql")
    ]
    migrations.sort(key=lambda m: (m.version, m.filename))
    duplicates = _duplicates(migrations)
    if duplicates:
        raise MigrationError(f"バージョンが重複しています: {', '.join(duplicates)}")
    return migrations


def _duplicates(migrations: list[Migration]) -> list[str]:
    seen: dict[str, list[str]] = {}
    for m in migrations:
        seen.setdefault(m.version, []).append(m.filename)
    return [f"{v}（{' / '.join(names)}）" for v, names in seen.items() if len(names) > 1]


def check_files(migrations_dir: Path) -> list[str]:
    """DB なしでファイルを検査し、問題の一覧を返す（空なら問題なし）

    バージョンの重複、ファイル名の形式、空のファイル、文に分けられないファイルを見る。
    """
    if not migrations_dir.is_dir():
        return [f"マイグレーションのディレクトリがありません: {migrations_dir}"]
    paths = sorted(migrations_dir.glob("*.sql"))
    problems: list[str] = []
    migrations = [Migration(version=version_of(p.name), filename=p.name, path=p) for p in paths]
    problems.extend(f"バージョンが重複しています: {d}" for d in _duplicates(migrations))
    for m in migrations:
        if not FILENAME_PATTERN.match(m.filename):
            problems.append(f"{m.filename}: ファイル名は YYYYMMDDHHMMSS_英小文字数字と_.sql にしてください")
        elif len(m.version) == 14:  # noqa: PLR2004
            try:
                datetime.strptime(m.version, VERSION_FORMAT)  # noqa: DTZ007  # 形式の確認だけ
            except ValueError:
                problems.append(f"{m.filename}: バージョンが日時として正しくありません")
        try:
            if not m.statements:
                problems.append(f"{m.filename}: 実行する文がありません")
        except SplitError as e:
            problems.append(f"{m.filename}: {e}")
    return problems


def slugify(description: str) -> str:
    """説明をファイル名に使える形（英小文字・数字・_）にする"""
    return re.sub(r"[^a-z0-9]+", "_", description.lower()).strip("_")


def new_migration(migrations_dir: Path, description: str, now: datetime | None = None) -> Path:
    """`<UTC の YYYYMMDDHHMMSS>_<slug>.sql` を作り、そのパスを返す"""
    slug = slugify(description)
    if not slug:
        raise MigrationError("説明は英字か数字を含めてください（ファイル名に使うため。例: add_likes_to_posts）")
    version = (now or datetime.now(UTC)).strftime(VERSION_FORMAT)
    if not migrations_dir.is_dir():
        raise MigrationError(f"マイグレーションのディレクトリがありません: {migrations_dir}")
    if any(version_of(p.name) == version for p in migrations_dir.glob("*.sql")):
        raise MigrationError(f"同じバージョン（{version}）のファイルがあります。1 秒おいて作り直してください")
    path = migrations_dir / f"{version}_{slug}.sql"
    path.write_text(
        f"-- {description}\n"
        "-- DSQL は 1 トランザクションに DDL を 1 つだけ。1 ファイル 1 DDL を勧める（文ごとに別のトランザクションで流す）\n"
        "-- 適用した後は書き換えない。直すときは新しいファイルを足す\n\n",
        encoding="utf-8",
    )
    return path
