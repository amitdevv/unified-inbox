"""Fetch recent Google Chat messages for an account.

Only works on Google Workspace accounts with the Chat API enabled and the chat
scopes granted. Personal @gmail accounts and accounts that haven't re-consented
will error here — we swallow it so the feed never breaks.
"""
from datetime import datetime, timezone

from googleapiclient.discovery import build

from .google_auth import load_credentials
from .config import ENABLE_CHAT


def _parse_time(rfc3339):
    """Chat createTime looks like '2026-06-22T10:00:00.000000Z'."""
    if not rfc3339:
        return None
    try:
        return datetime.fromisoformat(rfc3339.replace("Z", "+00:00"))
    except ValueError:
        return None


def fetch_chat(email, max_messages=20):
    if not ENABLE_CHAT:
        return []

    creds = load_credentials(email)
    if creds is None:
        return []

    try:
        service = build("chat", "v1", credentials=creds)
        spaces = service.spaces().list(pageSize=100).execute().get("spaces", [])

        out = []
        for space in spaces:
            space_name = space["name"]
            label = space.get("displayName") or "Direct message"
            resp = service.spaces().messages().list(
                parent=space_name, pageSize=5,
                orderBy="createTime desc",
            ).execute()
            for m in resp.get("messages", []):
                text = (m.get("text") or "").strip()
                if not text:
                    continue  # skip empty / attachment-only system messages
                ts = _parse_time(m.get("createTime"))
                out.append({
                    "id": m.get("name", f"{space_name}/{m.get('createTime')}"),
                    "source": "Chat",
                    "account": email,
                    "unread": True,  # Chat API has no read-state; show as notable
                    # Chat's API gives only an opaque user id (no name), so the
                    # conversation name goes in the "who/where" slot and the
                    # message text is the main content line.
                    "sender": label,
                    "title": text,
                    "snippet": "",
                    "date_text": ts.strftime("%b %d, %H:%M") if ts else "",
                    "ts": ts,
                    "link": "https://chat.google.com/",
                })
        return out[:max_messages]
    except Exception as e:
        # Personal account, missing scope, or org admin block — expected.
        print(f"[chat] {email}: {type(e).__name__}: {e}")
        return []
