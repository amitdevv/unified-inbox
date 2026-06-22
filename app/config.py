"""Central configuration: where files live and which Google permissions we ask for."""
import os

# Folder that contains the whole project (one level up from this file's folder).
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# You put the file you download from Google here.
CREDENTIALS_DIR = os.path.join(BASE_DIR, "credentials")
CLIENT_SECRET_FILE = os.path.join(CREDENTIALS_DIR, "client_secret.json")

# Each account you log in with gets its own token file saved here.
TOKEN_DIR = os.path.join(CREDENTIALS_DIR, "tokens")

# Make sure the folders exist so nothing crashes on first run.
os.makedirs(TOKEN_DIR, exist_ok=True)

# What we ask Google for permission to do. "readonly" = we can read, never change/delete.
GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
]

# Google Chat scopes. Only work on Google Workspace accounts, not personal
# @gmail. Accounts must be re-added after enabling so they grant the new
# Chat permission. See the README for the required Chat API configuration.
ENABLE_CHAT = True
CHAT_SCOPES = [
    "https://www.googleapis.com/auth/chat.spaces.readonly",
    "https://www.googleapis.com/auth/chat.messages.readonly",
]

SCOPES = GMAIL_SCOPES + (CHAT_SCOPES if ENABLE_CHAT else [])

# How many unread emails to pull per account (newest first).
MAX_PER_ACCOUNT = 30

# How often the background sync refreshes the local cache (seconds).
SYNC_INTERVAL_SECONDS = 180  # 3 minutes
