"""Pull fresh mail from Google into the local SQLite cache, and optionally
fire a desktop notification when genuinely new mail arrives.

Only this module touches both Google and the DB. The UI just reads the cache.
"""
import threading
import time
from datetime import datetime, timezone

from . import google_auth, gmail, chat, db, notify
from .config import SYNC_INTERVAL_SECONDS

_lock = threading.Lock()


def _iso_now():
    return datetime.now(timezone.utc).isoformat()


def sync_account(email):
    """Fetch one account, update its slice of the cache. Returns new-item count."""
    items = gmail.fetch_important(email) + chat.fetch_chat(email)
    return db.replace_account_messages(email, items)


def sync_all(announce=False):
    """Refresh every connected account.

    announce=True will pop a desktop notification if new mail arrived AND the
    user has notifications switched on. Returns total number of new items.
    """
    if not _lock.acquire(blocking=False):
        return 0  # a sync is already running
    try:
        total_new = 0
        for email in google_auth.list_accounts():
            try:
                total_new += sync_account(email)
            except Exception as e:
                print(f"[sync] {email} failed: {e}")
        db.set_meta("last_sync", _iso_now())

        if announce and total_new > 0 and _notifications_on():
            word = "message" if total_new == 1 else "messages"
            notify.send("Unified Inbox", f"{total_new} new important {word}")
        return total_new
    finally:
        _lock.release()


def _notifications_on():
    return db.get_meta("notifications_enabled", "1") == "1"


def start_background_sync():
    """Daemon thread: refresh on a timer. The first pass is silent (it just
    establishes a baseline); later passes announce truly new mail."""
    def loop():
        time.sleep(2)
        first = True
        while True:
            sync_all(announce=not first)
            first = False
            time.sleep(SYNC_INTERVAL_SECONDS)

    threading.Thread(target=loop, daemon=True, name="bg-sync").start()
