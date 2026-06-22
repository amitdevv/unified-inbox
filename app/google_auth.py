"""Handles logging in to Google and remembering each account.

One token file per email address lives in credentials/tokens/. When a token
expires we silently refresh it, so you log in to each account only once.
"""
import os
import glob

from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from .config import CLIENT_SECRET_FILE, TOKEN_DIR, SCOPES


def _token_path(email):
    return os.path.join(TOKEN_DIR, f"token_{email}.json")


def list_accounts():
    """Return the email addresses we already have a saved login for."""
    accounts = []
    for path in glob.glob(os.path.join(TOKEN_DIR, "token_*.json")):
        name = os.path.basename(path)
        email = name[len("token_"):-len(".json")]
        accounts.append(email)
    return sorted(accounts)


def load_credentials(email):
    """Load a saved login. Auto-refreshes if it expired. Returns None if missing."""
    path = _token_path(email)
    if not os.path.exists(path):
        return None
    creds = Credentials.from_authorized_user_file(path, SCOPES)
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        _save(email, creds)
    return creds


def _save(email, creds):
    with open(_token_path(email), "w") as f:
        f.write(creds.to_json())


def add_account():
    """Open a browser, let the user pick a Google account, save the login.

    Returns the email address that was authorized.
    """
    if not os.path.exists(CLIENT_SECRET_FILE):
        raise FileNotFoundError(
            "Missing credentials/client_secret.json. Download your OAuth client "
            "file from Google Cloud Console and put it there (see README)."
        )
    flow = InstalledAppFlow.from_client_secrets_file(CLIENT_SECRET_FILE, SCOPES)
    creds = flow.run_local_server(port=0)

    # Ask Gmail who we just logged in as, so we can name the token file.
    service = build("gmail", "v1", credentials=creds)
    email = service.users().getProfile(userId="me").execute()["emailAddress"]
    _save(email, creds)
    return email


def remove_account(email):
    path = _token_path(email)
    if os.path.exists(path):
        os.remove(path)
