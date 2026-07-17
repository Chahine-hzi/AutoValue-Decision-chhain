from __future__ import annotations

import os
import sqlite3
from pathlib import Path

from .config import DB_PATH, SCHEMA_PATH, ensure_directories


def get_connection(db_path: Path | str = DB_PATH, *, read_only: bool = False) -> sqlite3.Connection:
    ensure_directories()
    path = Path(db_path)

    if read_only:
        conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=30)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(path, timeout=60)

    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 60000;")
    if not read_only:
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = NORMAL;")
    return conn


def _add_column_if_missing(
    conn: sqlite3.Connection,
    table: str,
    column: str,
    definition: str,
) -> None:
    columns = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
    if column not in columns:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def apply_migrations(conn: sqlite3.Connection) -> None:
    # Colonnes V3. Elles restent optionnelles pour préserver la compatibilité V2.
    for column, definition in [
        ("version_brute", "TEXT"),
        ("motorisation_normalisee", "TEXT"),
        ("finition_normalisee", "TEXT"),
        ("boite_detail", "TEXT"),
        ("parsing_confidence", "REAL"),
    ]:
        _add_column_if_missing(conn, "fact_annonce", column, definition)

    for column, definition in [
        ("data_kind", "TEXT"),
        ("source_name", "TEXT"),
    ]:
        _add_column_if_missing(conn, "fact_analyse_achat", column, definition)


def initialize_database(db_path: Path | str = DB_PATH) -> Path:
    ensure_directories()
    path = Path(db_path)
    if not SCHEMA_PATH.exists():
        raise FileNotFoundError(f"Schéma SQL introuvable : {SCHEMA_PATH}")

    schema = SCHEMA_PATH.read_text(encoding="utf-8")
    with get_connection(path) as conn:
        conn.executescript(schema)
        apply_migrations(conn)
        conn.commit()
    return path


def reset_database(db_path: Path | str = DB_PATH) -> Path:
    path = Path(db_path)
    if path.exists():
        path.unlink()
    wal = Path(str(path) + "-wal")
    shm = Path(str(path) + "-shm")
    for sidecar in (wal, shm):
        if sidecar.exists():
            sidecar.unlink()
    return initialize_database(path)


def database_info(db_path: Path | str = DB_PATH) -> dict[str, object]:
    path = Path(db_path)
    return {
        "path": str(path),
        "exists": path.exists(),
        "size_mb": round(path.stat().st_size / 1024 / 1024, 1) if path.exists() else 0,
        "read_only_mode": os.getenv("AUTOVALUE_READ_ONLY", "0") == "1",
    }


if __name__ == "__main__":
    print(f"Base SQLite prête : {initialize_database()}")
