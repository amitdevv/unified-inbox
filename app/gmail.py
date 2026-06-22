"""Pull the important, unread emails from one Gmail account."""
from email.utils import parsedate_to_datetime

from googleapiclient.discovery import build

from .google_auth import load_credentials
from .config import MAX_PER_ACCOUNT


def _parse_date(date_header):
    """Turn an email Date: header into something sortable. None if it fails."""
    try:
        return parsedate_to_datetime(date_header)
    except (TypeError, ValueError):
        return None


def fetch_important(email, max_results=MAX_PER_ACCOUNT):
    """Return a list of important+unread emails for this account.

    Each item is a plain dict the dashboard can display directly.
    """
    creds = load_credentials(email)
    if creds is None:
        return []

    service = build("gmail", "v1", credentials=creds)

    # Recent inbox mail (read OR unread) from the last 2 days, PLUS any older
    # unread — minus promotions/social noise. So a just-arrived email shows up
    # even if you've already peeked at it in Gmail.
    listing = service.users().messages().list(
        userId="me",
        q="in:inbox -category:promotions -category:social "
          "(is:unread OR newer_than:2d)",
        maxResults=max_results,
    ).execute()

    out = []
    for ref in listing.get("messages", []):
        msg = service.users().messages().get(
            userId="me", id=ref["id"], format="metadata",
            metadataHeaders=["From", "Subject", "Date"],
        ).execute()
        headers = {h["name"]: h["value"] for h in msg["payload"]["headers"]}
        out.append({
            "id": ref["id"],
            "source": "Gmail",
            "account": email,
            "unread": "UNREAD" in msg.get("labelIds", []),
            "sender": headers.get("From", ""),
            "title": headers.get("Subject", "(no subject)"),
            "snippet": msg.get("snippet", ""),
            "date_text": headers.get("Date", ""),
            "ts": _parse_date(headers.get("Date", "")),
            # authuser= picks the right account by email; #all/<id> reliably
            # opens that exact message (avoids the u/<email> 404 bug).
            "link": f"https://mail.google.com/mail/?authuser={email}#all/{ref['id']}",
        })
    return out
