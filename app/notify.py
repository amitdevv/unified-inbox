"""Send a native GNOME desktop notification.

Uses notify-send (libnotify), which is present on GNOME. If it's missing for
any reason we silently do nothing rather than crash the sync.
"""
import os
import shutil
import subprocess

from .config import BASE_DIR

_ICON = os.path.join(BASE_DIR, "assets", "icon.png")


def send(title, body):
    exe = shutil.which("notify-send")
    if not exe:
        return
    try:
        cmd = [exe, "--app-name=Unified Inbox"]
        if os.path.exists(_ICON):
            cmd += ["--icon", _ICON]
        cmd += [title, body]
        subprocess.run(cmd, timeout=5, check=False)
    except Exception:
        pass  # never let a notification failure break syncing
