"""Unified Inbox — native GTK4 / libadwaita desktop app.

No web stack, no WebKit. Reuses the existing backend (auth, gmail, chat, db,
sync, notify) and renders a native GNOME UI. Single-instance, quits fully on
close (frees all RAM), background sync with desktop notifications.
"""
import os
# A mail list needs no GPU acceleration; the software renderer saves ~165 MB
# of RAM (GL/mesa maps large buffers into every accelerated window). Must be
# set before GTK initialises.
os.environ.setdefault("GSK_RENDERER", "cairo")

import threading
import webbrowser
from datetime import datetime, timezone

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, Adw, GLib, Gio, Gdk  # noqa: E402

from app import db, sync, google_auth  # noqa: E402
from app.config import SYNC_INTERVAL_SECONDS  # noqa: E402

APP_ID = "com.amit.unifiedinbox"
PAGE_SIZE = 12  # messages per page

CSS = b"""
.badge { font-size: 9px; font-weight: 800; color: #ffffff;
         padding: 1px 6px; border-radius: 5px; }
.badge-gmail { background: #ea4335; }
.badge-chat  { background: #1a8f4c; }
.sender-unread { font-weight: 800; font-size: 14px; }
.sender-read   { font-weight: 600; font-size: 14px; opacity: 0.72; }
.title-unread  { font-weight: 600; font-size: 13.5px; }
.title-read    { font-weight: 400; font-size: 13.5px; opacity: 0.78; }
.meta    { font-size: 11px; opacity: 0.5; }
.snippet { font-size: 12.5px; opacity: 0.62; }
.newdot  { color: #3584e4; font-weight: 800; }
.pager-label { font-size: 12px; opacity: 0.7; }
"""


def humanize(iso_str):
    if not iso_str:
        return "never"
    try:
        when = datetime.fromisoformat(iso_str)
    except ValueError:
        return iso_str
    secs = int((datetime.now(timezone.utc) - when).total_seconds())
    if secs < 60:
        return "just now"
    if secs < 3600:
        return f"{secs // 60} min ago"
    if secs < 86400:
        return f"{secs // 3600} h ago"
    return f"{secs // 86400} d ago"


class InboxWindow(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Unified Inbox")
        self.set_default_size(740, 820)
        self._syncing = False
        self.page = 0
        self.filter_source = "all"      # all | Gmail | Chat
        self.filter_account = "all"
        self.filter_unread = False
        self._filtered = []

        self.toasts = Adw.ToastOverlay()
        toolbar = Adw.ToolbarView()

        # ---------- header ----------
        header = Adw.HeaderBar()
        self.window_title = Adw.WindowTitle(title="Unified Inbox", subtitle="")
        header.set_title_widget(self.window_title)

        refresh_btn = Gtk.Button(icon_name="view-refresh-symbolic")
        refresh_btn.set_tooltip_text("Refresh")
        refresh_btn.connect("clicked", lambda *_: self.trigger_sync(announce=False))
        header.pack_start(refresh_btn)

        self.filter_btn = Gtk.MenuButton(icon_name="funnel-symbolic")
        self.filter_btn.set_tooltip_text("Filter")
        self.filter_btn.set_popover(self._build_filter_popover())
        header.pack_start(self.filter_btn)

        add_btn = Gtk.Button(icon_name="list-add-symbolic")
        add_btn.set_tooltip_text("Add account")
        add_btn.connect("clicked", self.on_add_account)
        header.pack_end(add_btn)

        self.notif_btn = Gtk.ToggleButton(icon_name="preferences-system-notifications-symbolic")
        self.notif_btn.set_tooltip_text("Notifications for new mail")
        self.notif_btn.set_active(db.get_meta("notifications_enabled", "1") == "1")
        self.notif_btn.connect("toggled", self.on_toggle_notifications)
        header.pack_end(self.notif_btn)

        self.menu_btn = Gtk.MenuButton(icon_name="open-menu-symbolic")
        self.menu_btn.set_tooltip_text("Accounts")
        self.menu_btn.set_popover(self._build_accounts_popover())
        header.pack_end(self.menu_btn)

        toolbar.add_top_bar(header)

        # ---------- content (fills full width) ----------
        self.listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.listbox.add_css_class("boxed-list")
        self.listbox.set_valign(Gtk.Align.START)
        self.listbox.connect("row-activated", self.on_row_activated)

        wrap = Gtk.Box(orientation=Gtk.Orientation.VERTICAL,
                       margin_top=14, margin_bottom=14,
                       margin_start=16, margin_end=16)
        wrap.append(self.listbox)
        self.scroller = Gtk.ScrolledWindow(child=wrap, vexpand=True)

        self.empty = Adw.StatusPage(icon_name="mail-unread-symbolic")
        self.stack = Gtk.Stack()
        self.stack.add_named(self.scroller, "list")
        self.stack.add_named(self.empty, "empty")
        toolbar.set_content(self.stack)

        # ---------- bottom pager ----------
        self.pager = self._build_pager()
        toolbar.add_bottom_bar(self.pager)

        self.toasts.set_child(toolbar)
        self.set_content(self.toasts)

        self.reload()
        self.trigger_sync(announce=False)  # silent baseline
        GLib.timeout_add_seconds(SYNC_INTERVAL_SECONDS,
                                 lambda: (self.trigger_sync(announce=True) or True))

    # ---------- popovers ----------
    def _build_filter_popover(self):
        pop = Gtk.Popover()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10,
                      margin_top=12, margin_bottom=12, margin_start=12, margin_end=12)
        box.set_size_request(220, -1)

        box.append(Gtk.Label(label="Source", xalign=0, css_classes=["meta"]))
        self.source_dd = Gtk.DropDown.new_from_strings(["All", "Gmail", "Chat"])
        self.source_dd.connect("notify::selected", self.on_filter_changed)
        box.append(self.source_dd)

        box.append(Gtk.Label(label="Account", xalign=0, css_classes=["meta"]))
        self._accounts_for_filter = ["All"] + google_auth.list_accounts()
        self.account_dd = Gtk.DropDown.new_from_strings(self._accounts_for_filter)
        self.account_dd.connect("notify::selected", self.on_filter_changed)
        box.append(self.account_dd)

        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8, margin_top=4)
        row.append(Gtk.Label(label="Unread only", xalign=0, hexpand=True))
        self.unread_sw = Gtk.Switch(active=self.filter_unread, valign=Gtk.Align.CENTER)
        self.unread_sw.connect("notify::active", self.on_filter_changed)
        row.append(self.unread_sw)
        box.append(row)

        pop.set_child(box)
        return pop

    def _build_accounts_popover(self):
        pop = Gtk.Popover()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4,
                      margin_top=8, margin_bottom=8, margin_start=8, margin_end=8)
        accounts = google_auth.list_accounts()
        if not accounts:
            box.append(Gtk.Label(label="No accounts connected"))
        else:
            box.append(Gtk.Label(label="Connected accounts", xalign=0, css_classes=["meta"]))
            for acc in accounts:
                row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                row.append(Gtk.Label(label=acc, xalign=0, hexpand=True))
                rm = Gtk.Button(icon_name="user-trash-symbolic", css_classes=["flat"])
                rm.set_tooltip_text(f"Disconnect {acc}")
                rm.connect("clicked", self.on_remove_account, acc)
                row.append(rm)
                box.append(row)
        pop.set_child(box)
        return pop

    def _build_pager(self):
        bar = Gtk.CenterBox(margin_top=6, margin_bottom=6, margin_start=12, margin_end=12)
        left = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10, halign=Gtk.Align.CENTER)
        self.prev_btn = Gtk.Button(icon_name="go-previous-symbolic")
        self.prev_btn.connect("clicked", self.on_prev)
        self.page_label = Gtk.Label(label="", css_classes=["pager-label"])
        self.next_btn = Gtk.Button(icon_name="go-next-symbolic")
        self.next_btn.connect("clicked", self.on_next)
        left.append(self.prev_btn)
        left.append(self.page_label)
        left.append(self.next_btn)
        bar.set_center_widget(left)
        return bar

    def _rebuild_menus(self):
        self.menu_btn.set_popover(self._build_accounts_popover())
        self.filter_btn.set_popover(self._build_filter_popover())

    # ---------- rendering ----------
    def reload(self):
        items = db.get_messages()

        def keep(it):
            if self.filter_source != "all" and it.get("source") != self.filter_source:
                return False
            if self.filter_account != "all" and it.get("account") != self.filter_account:
                return False
            if self.filter_unread and not it.get("unread"):
                return False
            return True

        self._filtered = [it for it in items if keep(it)]
        total = len(self._filtered)
        pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
        self.page = max(0, min(self.page, pages - 1))

        unread = sum(1 for it in items if it.get("unread"))
        self.window_title.set_subtitle(
            f"{unread} unread · {len(items)} total · synced {humanize(db.get_meta('last_sync'))}")

        child = self.listbox.get_first_child()
        while child:
            self.listbox.remove(child)
            child = self.listbox.get_first_child()

        if not self._filtered:
            self.stack.set_visible_child_name("empty")
            self.pager.set_visible(False)
            if google_auth.list_accounts():
                self.empty.set_title("Nothing here")
                self.empty.set_description("No messages match this filter.")
            else:
                self.empty.set_title("No accounts yet")
                self.empty.set_description("Click + to connect your first Gmail.")
            return False

        self.stack.set_visible_child_name("list")
        start = self.page * PAGE_SIZE
        for it in self._filtered[start:start + PAGE_SIZE]:
            self.listbox.append(self._make_row(it))

        self.pager.set_visible(pages > 1)
        self.page_label.set_text(f"Page {self.page + 1} of {pages}")
        self.prev_btn.set_sensitive(self.page > 0)
        self.next_btn.set_sensitive(self.page < pages - 1)
        return False

    def _make_row(self, item):
        row = Gtk.ListBoxRow(activatable=True)
        row._link = item.get("link") or ""
        unread = bool(item.get("unread"))

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4,
                        margin_top=11, margin_bottom=11, margin_start=14, margin_end=14)

        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        badge = Gtk.Label(label=item.get("source", ""), valign=Gtk.Align.CENTER)
        badge.add_css_class("badge")
        badge.add_css_class("badge-" + item.get("source", "gmail").lower())
        top.append(badge)

        sender = Gtk.Label(label=item.get("sender") or "", xalign=0)
        sender.add_css_class("sender-unread" if unread else "sender-read")
        sender.set_ellipsize(3)
        top.append(sender)

        if item.get("is_new"):
            dot = Gtk.Label(label="●")
            dot.add_css_class("newdot")
            top.append(dot)

        meta = Gtk.Label(label=item.get("account") or "", xalign=1, hexpand=True)
        meta.add_css_class("meta")
        meta.set_ellipsize(3)
        top.append(meta)
        outer.append(top)

        title = Gtk.Label(label=item.get("title") or "(no subject)", xalign=0,
                          wrap=True, lines=2, ellipsize=3)
        title.add_css_class("title-unread" if unread else "title-read")
        outer.append(title)

        if item.get("snippet"):
            snip = Gtk.Label(label=item["snippet"], xalign=0, wrap=True, lines=2, ellipsize=3)
            snip.add_css_class("snippet")
            outer.append(snip)

        when = Gtk.Label(label=item.get("date_text") or "", xalign=0)
        when.add_css_class("meta")
        outer.append(when)

        row.set_child(outer)
        return row

    # ---------- actions ----------
    def on_filter_changed(self, *_):
        i = self.source_dd.get_selected()
        self.filter_source = ["all", "Gmail", "Chat"][i] if i < 3 else "all"
        j = self.account_dd.get_selected()
        accs = self._accounts_for_filter
        self.filter_account = "all" if j == 0 or j >= len(accs) else accs[j]
        self.filter_unread = self.unread_sw.get_active()
        self.page = 0
        self.reload()

    def on_prev(self, _btn):
        if self.page > 0:
            self.page -= 1
            self.reload()

    def on_next(self, _btn):
        self.page += 1
        self.reload()

    def on_row_activated(self, _listbox, row):
        link = getattr(row, "_link", "")
        if link:
            threading.Thread(target=webbrowser.open, args=(link,), daemon=True).start()

    def trigger_sync(self, announce):
        if self._syncing:
            return
        self._syncing = True

        def work():
            try:
                sync.sync_all(announce=announce)
            finally:
                self._syncing = False
                GLib.idle_add(self.reload)
        threading.Thread(target=work, daemon=True).start()

    def on_add_account(self, _btn):
        self.toast("Opening Google sign-in in your browser…")

        def work():
            try:
                email = google_auth.add_account()
                sync.sync_account(email)
            except Exception as e:
                GLib.idle_add(self.toast, f"Couldn't add account: {e}")
                return
            GLib.idle_add(self._after_account_change)
        threading.Thread(target=work, daemon=True).start()

    def on_remove_account(self, _btn, email):
        google_auth.remove_account(email)
        db.delete_account(email)
        self._after_account_change()

    def _after_account_change(self):
        self._rebuild_menus()
        self.reload()
        return False

    def on_toggle_notifications(self, btn):
        db.set_meta("notifications_enabled", "1" if btn.get_active() else "0")

    def toast(self, text):
        self.toasts.add_toast(Adw.Toast(title=text, timeout=3))
        return False


class InboxApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.win = None

    def do_startup(self):
        Adw.Application.do_startup(self)
        db.init_db()
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def do_activate(self):
        if not self.win:
            self.win = InboxWindow(self)
        self.win.present()


if __name__ == "__main__":
    InboxApp().run(None)
