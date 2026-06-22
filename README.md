# 📥 Unified Inbox

A lightweight, **local-only** Linux desktop app that brings the important mail from **all your Gmail accounts** — plus **Google Chat** (for Workspace accounts) — into a single native window. No more juggling seven browser tabs to make sure you didn't miss anything.

Built with **GTK4 + libadwaita** (the native GNOME toolkit). Your email never leaves your machine — the app talks directly to Google's APIs from your computer and caches everything in a local SQLite database. It is strictly **read-only**: it can never send, delete, or modify anything.

---

## ✨ Features

- **One feed for every account** — unread + recent inbox mail from unlimited Gmail accounts, newest first.
- **Google Chat** — recent messages from Workspace accounts, mixed into the same feed.
- **Desktop notifications** — get a native GNOME notification when new important mail arrives (toggleable).
- **Filters** — by source (Gmail / Chat), by account, or unread-only.
- **Pagination** — clean pages instead of one endless scroll.
- **Light & dark** — follows your system theme automatically.
- **Privacy-first** — read-only Google scopes, everything stored locally, secrets are git-ignored.
- **Light on resources** — ~190 MB RAM while open, **0 when closed** (it fully quits — no background process).

---

## 🧠 How it works

```
┌─────────────────────────────────────┐
│   GTK4 window (gtk_app.py)           │  ← native UI, reads only the local cache
├─────────────────────────────────────┤
│   SQLite cache  (data/inbox.db)      │  ← instant load
├─────────────────────────────────────┤
│   Background sync (app/sync.py)      │  ← every few minutes, on a thread
├─────────────────────────────────────┤
│   Gmail API  +  Google Chat API      │  ← read-only, direct from your machine
└─────────────────────────────────────┘
```

---

## 📋 Requirements

- **Linux with GNOME** (or any desktop with **GTK4 + libadwaita** installed)
- **Python 3.10+**
- **PyGObject** (the system GTK bindings) — pre-installed on most GNOME systems
- A **free Google Cloud project** (takes ~5 minutes to set up — steps below)

On Fedora, the GTK pieces are already present. On Debian/Ubuntu:

```bash
sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-4.0 gir1.2-adw-1 libnotify-bin
```

---

## 🚀 Setup

### 1. Clone and install Python dependencies

```bash
git clone https://github.com/amitdevv/unified-inbox.git
cd unified-inbox

# Create a venv that can see the system GTK bindings
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
pip install -r requirements.txt
```

> The `--system-site-packages` flag matters — it lets the venv import your system's GTK4/PyGObject.

### 2. Get your Google API credentials (one-time, free)

Google requires this so the app can read **your own** mail securely. Nothing here is shared with anyone.

1. Go to the [Google Cloud Console](https://console.cloud.google.com/) and **create a new project**.
2. **APIs & Services → Library** → search **Gmail API** → **Enable**.
   *(Optional: also enable **Google Chat API** if you have a Workspace account — see step 4.)*
3. **APIs & Services → OAuth consent screen**:
   - User type: **External** → Create
   - App name: `Unified Inbox`, pick your email for support + developer contact
   - **Test users** → add **every Gmail address** you want to connect. (Test mode is fine — no Google verification needed.)
4. **APIs & Services → Credentials → Create Credentials → OAuth client ID**:
   - Application type: **Desktop app** → Create
   - Click **Download JSON**
5. Save that file as exactly:

   ```
   unified-inbox/credentials/client_secret.json
   ```

### 3. Run it

```bash
source .venv/bin/activate
python gtk_app.py
```

- Click **+ (Add account)** → a browser opens → sign in → allow.
  - You'll see a *"Google hasn't verified this app"* screen — that's expected (it's **your** app in test mode). Click **Continue / Advanced → Go to Unified Inbox**.
- Repeat for each account.
- Your feed fills with unread + recent mail. Click any item to open it in your browser.

### 4. Install it to your app menu (optional)

```bash
./install-app.sh
```

Now search **Unified Inbox** in GNOME Activities and launch it like any other app.

---

## 💬 Google Chat (Workspace accounts only)

Google Chat works **only on Google Workspace accounts**, not personal `@gmail.com` (Google's API restriction). To enable it:

1. In the Cloud Console, **enable the Google Chat API**.
2. **Important:** open the **Google Chat API → Configuration** tab and fill it in (App name, an avatar URL, a description, interactivity off). Without this, every Chat call returns `404 "Google Chat app not found"`.
3. In `app/config.py`, set `ENABLE_CHAT = True`.
4. Re-add your Workspace account in the app so it grants the Chat permission.

> Note: the Chat API only returns an opaque user ID (not a display name), so chat items show the **conversation name** + the **message text**, not the sender's name. Your org admin can also block third-party Chat API access.

---

## ⚙️ Configuration

Edit `app/config.py`:

| Setting | Default | Meaning |
|---|---|---|
| `MAX_PER_ACCOUNT` | `30` | How many messages to pull per account |
| `SYNC_INTERVAL_SECONDS` | `180` | How often the background sync runs |
| `ENABLE_CHAT` | `True` | Whether to fetch Google Chat |

The mail filter lives in `app/gmail.py` (`in:inbox -category:promotions -category:social (is:unread OR newer_than:2d)`) — tweak it to taste.

---

## 🔒 Privacy & security

- **Read-only**: the only Google scopes requested are `gmail.readonly` (and optionally Chat read scopes). The app physically cannot send or delete mail.
- **Local-only**: your mail is cached in `data/inbox.db` on your machine and never uploaded anywhere.
- **Secrets stay out of git**: `client_secret.json`, your login tokens, and the local database are all git-ignored.

---

## 🧩 Limitations

- **WhatsApp / Instagram / Twitter**: not supported. There's no safe official API for personal WhatsApp chats.
- **Google Chat**: Workspace accounts only, no sender names, shows recent (not strictly unread).
- **RAM**: ~190 MB while open. This is the realistic floor for a Python + GTK4 app; a compiled rewrite could go lower.

---

## 🛠️ Tech stack

- **UI**: GTK4 + libadwaita (PyGObject)
- **Backend**: Python, Google API Python Client (read-only)
- **Storage**: SQLite (standard library)
- **Notifications**: libnotify (`notify-send`)

---

## 📁 Project layout

```
unified-inbox/
├── gtk_app.py            # the native GTK4 app (UI + app lifecycle)
├── app/
│   ├── config.py         # settings
│   ├── google_auth.py    # OAuth login + token management
│   ├── gmail.py          # fetch Gmail
│   ├── chat.py           # fetch Google Chat
│   ├── db.py             # SQLite cache
│   ├── sync.py           # Google → cache, background thread
│   └── notify.py         # desktop notifications
├── assets/icon.svg       # app icon
├── install-app.sh        # adds it to the GNOME app menu
├── unified-inbox.desktop # launcher (paths filled in by install-app.sh)
└── requirements.txt
```

---

## 📄 License

MIT — see [LICENSE](LICENSE). Use it, fork it, improve it.

---

## 🤝 Contributing

Issues and pull requests welcome. Some good first ideas: resolve Chat sender names, add a system-tray icon, support more providers, or a compiled (Rust/Vala) UI for lower RAM.
