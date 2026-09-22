from __future__ import annotations

import json
import sqlite3
import threading
import weakref
from datetime import UTC, datetime
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS pages (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT    NOT NULL,
    wiki_path   TEXT    NOT NULL UNIQUE,
    page_type   TEXT,
    sources     TEXT,           -- JSON list of raw/ relative paths
    confidence  REAL    DEFAULT 0.5,
    created_at  TEXT,
    updated_at  TEXT,
    tags        TEXT            -- JSON list
);

CREATE TABLE IF NOT EXISTS raw_docs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    path            TEXT    NOT NULL UNIQUE,
    ingested_at     TEXT,
    compiled_at     TEXT,           -- NULL until compiled
    size_bytes      INTEGER,
    title           TEXT,
    url             TEXT,
    source_type     TEXT,
    relevance_score REAL,
    content_hash    TEXT
);
CREATE INDEX IF NOT EXISTS idx_raw_url ON raw_docs(url);
CREATE INDEX IF NOT EXISTS idx_raw_hash ON raw_docs(content_hash);
"""

# Columns added after Phase 1 — applied via _migrate() to existing DBs
_RAW_DOC_MIGRATIONS = {
    "title": "TEXT",
    "url": "TEXT",
    "source_type": "TEXT",
    "relevance_score": "REAL",
    "content_hash": "TEXT",
}


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _migrate(conn: sqlite3.Connection) -> None:
    existing = {row[1] for row in conn.execute("PRAGMA table_info(raw_docs)")}
    for col, ddl in _RAW_DOC_MIGRATIONS.items():
        if col not in existing:
            conn.execute(f"ALTER TABLE raw_docs ADD COLUMN {col} {ddl}")
    conn.commit()


def _migrate_paths(conn: sqlite3.Connection, root: Path) -> None:
    """Rewrite any stored absolute paths to relative paths under *root*."""
    for row in conn.execute("SELECT id, path FROM raw_docs").fetchall():
        p = Path(row[1])
        if p.is_absolute():
            try:
                rel = str(p.relative_to(root))
                conn.execute("UPDATE raw_docs SET path=? WHERE id=?", (rel, row[0]))
            except ValueError:
                pass
    for row in conn.execute("SELECT id, wiki_path FROM pages").fetchall():
        p = Path(row[1])
        if p.is_absolute():
            try:
                rel = str(p.relative_to(root))
                conn.execute("UPDATE pages SET wiki_path=? WHERE id=?", (rel, row[0]))
            except ValueError:
                pass
    conn.commit()


class MetaIndex:
    """SQLite metadata index.

    Use as a context manager for deterministic cleanup:

        with MetaIndex(layout.meta_db, layout.root) as index:
            ...

    A `weakref.finalize` also closes the connection when the object is garbage-
    collected, so an exception before an explicit `close()` (CLI) or a dropped
    `@st.cache_resource` entry (Streamlit UI) does not leak the connection.
    """

    def __init__(self, db_path: Path, root: Path):
        self._root = root
        # check_same_thread=False lets Streamlit's worker threads share the cached connection
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_SCHEMA)
        self._conn.commit()
        _migrate(self._conn)
        _migrate_paths(self._conn, root)
        self._lock = threading.Lock()
        # Closes the connection on GC; idempotent (runs at most once).
        self._finalize = weakref.finalize(self, self._conn.close)

    def _rel(self, path: Path) -> str:
        """Return a string path relative to the KB root."""
        if path.is_absolute():
            return str(path.relative_to(self._root))
        return str(path)

    def _abs_row(self, row: sqlite3.Row) -> dict:
        """Convert a Row to a dict, rewriting relative path fields to absolute."""
        d = dict(row)
        if d.get("path") is not None:
            p = Path(d["path"])
            if not p.is_absolute():
                d["path"] = str(self._root / p)
        if d.get("wiki_path") is not None:
            p = Path(d["wiki_path"])
            if not p.is_absolute():
                d["wiki_path"] = str(self._root / p)
        return d

    # --- raw docs ---

    def upsert_raw_doc(
        self,
        path: Path,
        *,
        url: str | None = None,
        source_type: str | None = None,
        relevance_score: float | None = None,
        content_hash: str | None = None,
        title: str | None = None,
    ) -> None:
        rel = self._rel(path)
        abs_path = path if path.is_absolute() else self._root / path
        with self._lock:
            self._conn.execute(
                "INSERT INTO raw_docs "
                "(path, ingested_at, size_bytes, title, url, source_type, relevance_score, content_hash) "
                "VALUES (?,?,?,?,?,?,?,?) "
                "ON CONFLICT(path) DO UPDATE SET "
                "ingested_at=excluded.ingested_at, size_bytes=excluded.size_bytes, "
                "title=COALESCE(excluded.title, raw_docs.title), "
                "url=COALESCE(excluded.url, raw_docs.url), "
                "source_type=COALESCE(excluded.source_type, raw_docs.source_type), "
                "relevance_score=COALESCE(excluded.relevance_score, raw_docs.relevance_score), "
                "content_hash=COALESCE(excluded.content_hash, raw_docs.content_hash)",
                (
                    rel,
                    _now(),
                    abs_path.stat().st_size,
                    title,
                    url,
                    source_type,
                    relevance_score,
                    content_hash,
                ),
            )
            self._conn.commit()

    def mark_compiled(self, raw_path: Path) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE raw_docs SET compiled_at=? WHERE path=?",
                (_now(), self._rel(raw_path)),
            )
            self._conn.commit()

    def pending_raw_docs(self) -> list[dict]:
        rows = self._conn.execute(
            "SELECT * FROM raw_docs WHERE compiled_at IS NULL ORDER BY ingested_at"
        ).fetchall()
        return [self._abs_row(r) for r in rows]

    def all_raw_docs(self) -> list[dict]:
        rows = self._conn.execute(
            "SELECT * FROM raw_docs ORDER BY ingested_at"
        ).fetchall()
        return [self._abs_row(r) for r in rows]

    def find_by_url(self, url: str) -> dict | None:
        row = self._conn.execute(
            "SELECT * FROM raw_docs WHERE url=?", (url,)
        ).fetchone()
        return self._abs_row(row) if row else None

    def find_by_hash(self, content_hash: str) -> dict | None:
        row = self._conn.execute(
            "SELECT * FROM raw_docs WHERE content_hash=?", (content_hash,)
        ).fetchone()
        return self._abs_row(row) if row else None

    # --- wiki pages ---

    def upsert_page(
        self,
        title: str,
        wiki_path: Path,
        page_type: str,
        sources: list[str],
        confidence: float,
        tags: list[str],
    ) -> None:
        now = _now()
        rel = self._rel(wiki_path)
        with self._lock:
            self._conn.execute(
                "INSERT INTO pages "
                "(title, wiki_path, page_type, sources, confidence, created_at, updated_at, tags) "
                "VALUES (?,?,?,?,?,?,?,?) "
                "ON CONFLICT(wiki_path) DO UPDATE SET "
                "title=excluded.title, page_type=excluded.page_type, "
                "sources=excluded.sources, confidence=excluded.confidence, "
                "updated_at=excluded.updated_at, tags=excluded.tags",
                (
                    title,
                    rel,
                    page_type,
                    json.dumps(sources),
                    confidence,
                    now,
                    now,
                    json.dumps(tags),
                ),
            )
            self._conn.commit()

    def all_pages(self) -> list[dict]:
        rows = self._conn.execute("SELECT * FROM pages ORDER BY title").fetchall()
        return [self._abs_row(r) for r in rows]

    def close(self) -> None:
        # weakref.finalize is idempotent — calling it again after GC is a no-op.
        self._finalize()

    def __enter__(self) -> MetaIndex:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
