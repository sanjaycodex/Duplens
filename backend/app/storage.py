"""SQLite persistence helpers for images and computed hashes."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from app.config import DB_PATH

_CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS images (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    filename TEXT NOT NULL UNIQUE,
    path TEXT NOT NULL,
    url TEXT,
    source TEXT NOT NULL DEFAULT 'upload',
    sha256 TEXT,
    phash_hex TEXT,
    dhash_hex TEXT,
    width INTEGER,
    height INTEGER,
    file_size INTEGER,
    error TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


def _connect(db_path: Path | None = None) -> sqlite3.Connection:
    """Open a SQLite connection with row-factory enabled."""
    target = Path(db_path) if db_path is not None else DB_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target))
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Path | None = None) -> None:
    """Initialize the SQLite schema if it does not already exist."""
    with _connect(db_path) as conn:
        conn.execute(_CREATE_TABLE_SQL)
        conn.commit()


def upsert_image(record: dict[str, Any], db_path: Path | None = None) -> dict[str, Any]:
    """Insert or update an image record keyed by filename."""
    init_db(db_path)
    with _connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO images (
                filename, path, url, source, sha256, phash_hex, dhash_hex,
                width, height, file_size, error
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(filename) DO UPDATE SET
                path = excluded.path,
                url = excluded.url,
                source = excluded.source,
                sha256 = excluded.sha256,
                phash_hex = excluded.phash_hex,
                dhash_hex = excluded.dhash_hex,
                width = excluded.width,
                height = excluded.height,
                file_size = excluded.file_size,
                error = excluded.error
            """,
            (
                record["filename"],
                record["path"],
                record.get("url"),
                record.get("source", "upload"),
                record.get("sha256"),
                record.get("phash_hex"),
                record.get("dhash_hex"),
                record.get("width"),
                record.get("height"),
                record.get("file_size"),
                record.get("error"),
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM images WHERE filename = ?",
            (record["filename"],),
        ).fetchone()
    return dict(row) if row is not None else record


def list_images(db_path: Path | None = None) -> list[dict[str, Any]]:
    """Return all stored image records ordered by filename."""
    init_db(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute("SELECT * FROM images ORDER BY filename ASC").fetchall()
    return [dict(row) for row in rows]


def get_image_by_filename(filename: str, db_path: Path | None = None) -> dict[str, Any] | None:
    """Fetch a single stored image record by its filename."""
    init_db(db_path)
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM images WHERE filename = ?",
            (filename,),
        ).fetchone()
    return dict(row) if row is not None else None


def count_images(db_path: Path | None = None) -> int:
    """Return the total number of stored image records."""
    init_db(db_path)
    with _connect(db_path) as conn:
        row = conn.execute("SELECT COUNT(*) AS cnt FROM images").fetchone()
    return int(row["cnt"]) if row is not None else 0


def clear_images(db_path: Path | None = None) -> None:
    """Delete all stored image records (useful for tests or resets)."""
    init_db(db_path)
    with _connect(db_path) as conn:
        conn.execute("DELETE FROM images")
        conn.commit()
