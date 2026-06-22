"""Local SQLite cache so the app loads instantly and can tell what's new.

Nothing here talks to Google. It just stores what sync.py fetched, so the
window can open immediately from disk instead of waiting on the network.
"""
import os
import sqlite3
from datetime import datetime, timezone

from .config import BASE_DIR

DATA_DIR = os.path.join(BASE_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)
DB_PATH = os.path.join(DATA_DIR, "inbox.db")


def _now():
    return datetime.now(timezone.utc).isoformat()


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS messages (
                account       TEXT NOT NULL,
                id            TEXT NOT NULL,
                source        TEXT,
                sender        TEXT,
                title         TEXT,
                snippet       TEXT,
                date_text     TEXT,
                ts            TEXT,          -- ISO timestamp, sortable; may be NULL
                link          TEXT,
                unread        INTEGER DEFAULT 1,
                first_seen_at TEXT,          -- when WE first cached it -> "new" badge
                fetched_at    TEXT,
                PRIMARY KEY (account, id)
            );

            CREATE TABLE IF NOT EXISTS meta (
                key   TEXT PRIMARY KEY,
                value TEXT
            );
            """
        )
        # Migration for DBs created before the unread column existed.
        try:
            conn.execute("ALTER TABLE messages ADD COLUMN unread INTEGER DEFAULT 1")
        except sqlite3.OperationalError:
            pass  # already there


def get_meta(key, default=None):
    with get_connection() as conn:
        row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default


def set_meta(key, value):
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO meta(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, str(value)),
        )


def replace_account_messages(account, items):
    """Make the DB for this account exactly match the freshly fetched items.

    New items get a first_seen_at stamp (so we can flag them as new). Items no
    longer present (you read/archived them) are deleted. Returns how many were new.
    """
    now = _now()
    with get_connection() as conn:
        existing = {
            row["id"]: row["first_seen_at"]
            for row in conn.execute(
                "SELECT id, first_seen_at FROM messages WHERE account = ?", (account,)
            )
        }
        fresh_ids = {item["id"] for item in items}
        new_count = 0

        for item in items:
            is_new = item["id"] not in existing
            if is_new:
                new_count += 1
            first_seen = existing.get(item["id"], now)
            ts = item["ts"]
            ts_str = ts.isoformat() if hasattr(ts, "isoformat") else (ts or None)
            conn.execute(
                """
                INSERT INTO messages
                  (account, id, source, sender, title, snippet, date_text, ts,
                   link, unread, first_seen_at, fetched_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(account, id) DO UPDATE SET
                  source=excluded.source, sender=excluded.sender,
                  title=excluded.title, snippet=excluded.snippet,
                  date_text=excluded.date_text, ts=excluded.ts,
                  link=excluded.link, unread=excluded.unread,
                  fetched_at=excluded.fetched_at
                """,
                (account, item["id"], item.get("source"), item.get("sender"),
                 item.get("title"), item.get("snippet"), item.get("date_text"),
                 ts_str, item.get("link"), 1 if item.get("unread", True) else 0,
                 first_seen, now),
            )

        # Drop anything this account no longer has (handled/read elsewhere).
        stale = [mid for mid in existing if mid not in fresh_ids]
        for mid in stale:
            conn.execute(
                "DELETE FROM messages WHERE account = ? AND id = ?", (account, mid)
            )
    return new_count


def delete_account(account):
    with get_connection() as conn:
        conn.execute("DELETE FROM messages WHERE account = ?", (account,))


def get_messages():
    """All cached messages, newest first. Items without a ts sink to the bottom."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM messages ORDER BY (ts IS NULL), ts DESC"
        ).fetchall()
        return [dict(r) for r in rows]
