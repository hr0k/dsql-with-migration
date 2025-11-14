import hashlib
from pathlib import Path

from settings import const


def calculate_checksum(file_path):
    sha256_hash = hashlib.sha256()
    with Path(file_path).open("rb") as f:
        for byte_block in iter(lambda: f.read(const.CHUNK_SIZE), b""):
            sha256_hash.update(byte_block)
    return sha256_hash.hexdigest()


def get_migration_files():
    migrations_dir = Path(__file__).parent.parent / "migrations"

    if not migrations_dir.exists():
        return []

    sql_files = sorted(migrations_dir.glob("*.sql"))
    return [
        {
            "version": sql_file.stem.split("_")[0],
            "filename": sql_file.name,
            "path": sql_file,
        }
        for sql_file in sql_files
    ]
