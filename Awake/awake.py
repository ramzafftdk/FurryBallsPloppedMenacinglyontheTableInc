#!/usr/bin/env python3
"""Awake - a Caffeine-style tray toggle for Linux (tuned for XFCE / X11).

While active it keeps the screen on and fully lit by:
  * holding inhibit cookies on org.freedesktop.ScreenSaver / org.xfce.ScreenSaver
    and org.freedesktop.PowerManagement (released automatically if Awake dies),
  * switching xfce4-power-manager into presentation mode (restored afterwards),
  * turning off X11 screensaver blanking and DPMS (restored afterwards),
  * poking the screensaver with "user activity" every 30 s as a safety net.

Left-click the tray icon to toggle. Right-click for timers and options.
"""
import json
import os
import shutil
import signal
import subprocess
import sys
import time

import warnings
import gi

warnings.filterwarnings("ignore", category=DeprecationWarning)

gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib, Gtk  # noqa: E402

APP = "Awake"
CONFIG_DIR = os.path.join(GLib.get_user_config_dir(), "awake")
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.json")
STATE_FILE = os.path.join(CONFIG_DIR, "restore.json")  # settings to restore after a crash
AUTOSTART = os.path.join(GLib.get_user_config_dir(), "autostart", "awake.desktop")
ICON_DIR = os.path.join(os.path.dirname(os.path.realpath(__file__)), "icons")
if not os.path.isdir(ICON_DIR):
    ICON_DIR = os.path.join(GLib.get_user_data_dir(), "awake", "icons")
ICON_ON = os.path.join(ICON_DIR, "awake-on.svg")
ICON_OFF = os.path.join(ICON_DIR, "awake-off.svg")

DEFAULT_CONFIG = {
    "watch_apps": ["stremio"],   # auto-activate while any of these processes run
    "auto_watch": True,
    "start_active": False,
}

# (bus name, object path, interface, inhibit method, uninhibit method, flavour)
INHIBITORS = [
    ("org.freedesktop.ScreenSaver", "/org/freedesktop/ScreenSaver",
     "org.freedesktop.ScreenSaver", "Inhibit", "UnInhibit", "ss"),
    ("org.xfce.ScreenSaver", "/org/xfce/ScreenSaver",
     "org.xfce.ScreenSaver", "Inhibit", "UnInhibit", "ss"),
    ("org.mate.ScreenSaver", "/org/mate/ScreenSaver",
     "org.mate.ScreenSaver", "Inhibit", "UnInhibit", "ss"),
    ("org.freedesktop.PowerManagement", "/org/freedesktop/PowerManagement/Inhibit",
     "org.freedesktop.PowerManagement.Inhibit", "Inhibit", "UnInhibit", "ss"),
    ("org.gnome.SessionManager", "/org/gnome/SessionManager",
     "org.gnome.SessionManager", "Inhibit", "Uninhibit", "gnome"),
]
ACTIVITY_TARGETS = [
    ("org.xfce.ScreenSaver", "/org/xfce/ScreenSaver", "org.xfce.ScreenSaver"),
    ("org.freedesktop.ScreenSaver", "/org/freedesktop/ScreenSaver", "org.freedesktop.ScreenSaver"),
    ("org.mate.ScreenSaver", "/org/mate/ScreenSaver", "org.mate.ScreenSaver"),
]


def run(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None


def load_json(path, default):
    try:
        with open(path) as f:
            data = json.load(f)
        return {**default, **data} if isinstance(default, dict) else data
    except (OSError, ValueError):
        return dict(default) if isinstance(default, dict) else default


def save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


def running_process_names():
    names = set()
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            with open(f"/proc/{pid}/comm") as f:
                names.add(f.read().strip().lower())
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                arg0 = f.read().split(b"\0", 1)[0].decode(errors="ignore")
            names.add(os.path.basename(arg0).lower())
        except OSError:
            pass
    return names


class Keeper:
    """Does the actual work of keeping the display awake."""

    def __init__(self):
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.cookies = []
        self.active = False
        self.restore = {}
        self.poke_id = 0
        # Restore settings left behind if a previous run crashed while active.
        leftover = load_json(STATE_FILE, None)
        if leftover:
            self._restore_settings(leftover)

    # ---------- D-Bus inhibit ----------
    def _call(self, name, path, iface, method, params, reply=None):
        return self.bus.call_sync(name, path, iface, method, params,
                                  GLib.VariantType(reply) if reply else None,
                                  Gio.DBusCallFlags.NO_AUTO_START, 2000, None)

    def _inhibit_all(self, reason):
        for name, path, iface, inh, uninh, kind in INHIBITORS:
            try:
                if kind == "gnome":
                    # flags 8 = inhibit idle
                    params = GLib.Variant("(susu)", (APP, 0, reason, 8))
                    res = self._call(name, path, iface, inh, params, "(u)")
                else:
                    params = GLib.Variant("(ss)", (APP, reason))
                    res = self._call(name, path, iface, inh, params, "(u)")
                self.cookies.append((name, path, iface, uninh, res.unpack()[0]))
            except GLib.Error:
                pass  # that service isn't running here; fine

    def _uninhibit_all(self):
        for name, path, iface, uninh, cookie in self.cookies:
            try:
                self._call(name, path, iface, uninh, GLib.Variant("(u)", (cookie,)))
            except GLib.Error:
                pass
        self.cookies = []

    def _poke(self):
        for name, path, iface in ACTIVITY_TARGETS:
            try:
                self._call(name, path, iface, "SimulateUserActivity", None)
            except GLib.Error:
                pass
        if shutil.which("xset"):
            run(["xset", "s", "reset"])
        return True

    # ---------- XFCE / X11 settings ----------
    def _xfpm_get(self, prop):
        r = run(["xfconf-query", "-c", "xfce4-power-manager", "-p", prop])
        return r.stdout.strip() if r and r.returncode == 0 else None

    def _apply_settings(self):
        restore = {}
        if shutil.which("xfconf-query"):
            prop = "/xfce4-power-manager/presentation-mode"
            restore["presentation_mode"] = self._xfpm_get(prop)  # None = unset
            run(["xfconf-query", "-c", "xfce4-power-manager", "-p", prop,
                 "-n", "-t", "bool", "-s", "true"])
        if shutil.which("xset"):
            q = run(["xset", "q"])
            if q and q.returncode == 0:
                out = q.stdout
                timeout = "0"
                for line in out.splitlines():
                    if "timeout:" in line:
                        timeout = line.split("timeout:")[1].split()[0]
                restore["xset_timeout"] = timeout
                restore["dpms"] = "DPMS is Enabled" in out
            run(["xset", "s", "off"])
            run(["xset", "-dpms"])
        save_json(STATE_FILE, restore)
        self.restore = restore

    def _restore_settings(self, restore):
        if "presentation_mode" in restore and shutil.which("xfconf-query"):
            prop = "/xfce4-power-manager/presentation-mode"
            val = restore["presentation_mode"]
            if val is None:
                run(["xfconf-query", "-c", "xfce4-power-manager", "-p", prop, "-r"])
            else:
                run(["xfconf-query", "-c", "xfce4-power-manager", "-p", prop,
                     "-t", "bool", "-s", val])
        if shutil.which("xset"):
            if "xset_timeout" in restore:
                t = restore["xset_timeout"]
                run(["xset", "s", t] if t != "0" else ["xset", "s", "off"])
            if restore.get("dpms"):
                run(["xset", "+dpms"])
        try:
            os.remove(STATE_FILE)
        except OSError:
            pass

    # ---------- public ----------
    def start(self, reason):
        if self.active:
            return
        self._inhibit_all(reason)
        self._apply_settings()
        self._poke()
        self.poke_id = GLib.timeout_add_seconds(30, self._poke)
        self.active = True

    def stop(self):
        if not self.active:
            return
        if self.poke_id:
            GLib.source_remove(self.poke_id)
            self.poke_id = 0
        self._uninhibit_all()
        self._restore_settings(self.restore)
        self.restore = {}
        self.active = False


class AwakeTray:
    def __init__(self, start_active=None, on_quit=Gtk.main_quit):
        self.on_quit = on_quit
        self.suppressed = False      # user turned it off while a watched app runs
        self.config = load_json(CONFIG_FILE, DEFAULT_CONFIG)
        self.keeper = Keeper()
        self.manual = False          # user switched it on
        self.auto = False            # a watched app is running
        self.auto_app = None
        self.until = None            # monotonic deadline for timed mode
        self.timer_id = 0

        self.icon = Gtk.StatusIcon()
        self.icon.set_title(APP)
        self.icon.connect("activate", lambda *_: self.toggle())
        self.icon.connect("popup-menu", self.on_menu)

        if start_active if start_active is not None else self.config["start_active"]:
            self.set_manual(True)
        self.check_watch()
        GLib.timeout_add_seconds(5, self.check_watch)
        GLib.timeout_add_seconds(15, self.tick)
        self.refresh()

    # ---------- state ----------
    def refresh(self):
        want = self.manual or self.auto
        if want and not self.keeper.active:
            self.keeper.start("Keeping the screen awake")
        elif not want and self.keeper.active:
            self.keeper.stop()

        if self.manual and self.until:
            mins = max(1, int((self.until - time.monotonic()) / 60 + 0.999))
            tip = f"{APP}: ON — screen stays on for {mins} more min"
        elif self.manual:
            tip = f"{APP}: ON — screen stays on until you turn it off"
        elif self.auto:
            tip = f"{APP}: ON — while {self.auto_app} is running"
        else:
            tip = f"{APP}: off — screen may dim and sleep normally"
        self.icon.set_from_file(ICON_ON if self.keeper.active else ICON_OFF)
        self.icon.set_tooltip_text(tip + "\nClick to toggle, right-click for options")

    def set_manual(self, on, minutes=None):
        self.manual = on
        self.until = time.monotonic() + minutes * 60 if (on and minutes) else None
        if not on and self.auto:
            # User explicitly switched off: ignore the watched app until it exits.
            self.auto = False
            self.suppressed = True
        self.refresh()

    def toggle(self):
        self.set_manual(not self.keeper.active)

    def tick(self):
        if self.manual and self.until and time.monotonic() >= self.until:
            self.set_manual(False)
        else:
            self.refresh()
        return True

    def check_watch(self):
        found = None
        if self.config["auto_watch"] and self.config["watch_apps"]:
            procs = running_process_names()
            for app in self.config["watch_apps"]:
                if app.lower() in procs:
                    found = app
                    break
        if not found:
            self.suppressed = False
        new_auto = bool(found) and not self.suppressed
        if new_auto != self.auto or found != self.auto_app:
            self.auto, self.auto_app = new_auto, found
            self.refresh()
        return True

    # ---------- menu ----------
    def on_menu(self, icon, button, time_):
        menu = Gtk.Menu()

        def item(label, cb, sensitive=True):
            mi = Gtk.MenuItem(label=label)
            mi.connect("activate", lambda *_: cb())
            mi.set_sensitive(sensitive)
            menu.append(mi)

        def check(label, active, cb):
            mi = Gtk.CheckMenuItem(label=label)
            mi.set_active(active)
            mi.connect("toggled", lambda w: cb(w.get_active()))
            menu.append(mi)

        if self.keeper.active:
            item("Turn off (allow sleep)", lambda: self.set_manual(False))
        else:
            item("Keep screen on", lambda: self.set_manual(True))
        menu.append(Gtk.SeparatorMenuItem())
        for label, mins in (("For 15 minutes", 15), ("For 30 minutes", 30),
                            ("For 1 hour", 60), ("For 2 hours", 120), ("For 4 hours", 240)):
            item(label, lambda m=mins: self.set_manual(True, m))
        menu.append(Gtk.SeparatorMenuItem())
        apps = ", ".join(self.config["watch_apps"]) or "nothing"
        check(f"Auto-on while running: {apps}", self.config["auto_watch"], self.set_auto_watch)
        item("Edit watched apps…", self.edit_apps)
        check("Start Awake at login", os.path.exists(AUTOSTART), self.set_autostart)
        menu.append(Gtk.SeparatorMenuItem())
        item("Quit", self.quit)
        menu.show_all()
        menu.popup(None, None, Gtk.StatusIcon.position_menu, icon, button, time_)

    def set_auto_watch(self, on):
        self.config["auto_watch"] = on
        save_json(CONFIG_FILE, self.config)
        self.check_watch()

    def edit_apps(self):
        dlg = Gtk.Dialog(title=f"{APP} — watched apps", flags=0)
        dlg.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Save", Gtk.ResponseType.OK)
        dlg.set_default_response(Gtk.ResponseType.OK)
        box = dlg.get_content_area()
        box.set_spacing(8)
        box.set_border_width(12)
        box.add(Gtk.Label(label="Keep the screen on automatically while any of these\n"
                                "programs are running (process names, comma-separated):",
                          xalign=0))
        entry = Gtk.Entry(text=", ".join(self.config["watch_apps"]))
        entry.set_activates_default(True)
        box.add(entry)
        dlg.show_all()
        if dlg.run() == Gtk.ResponseType.OK:
            self.config["watch_apps"] = [a.strip() for a in entry.get_text().split(",") if a.strip()]
            save_json(CONFIG_FILE, self.config)
            self.check_watch()
        dlg.destroy()

    def set_autostart(self, on):
        if on:
            os.makedirs(os.path.dirname(AUTOSTART), exist_ok=True)
            exe = shutil.which("awake") or os.path.realpath(__file__)
            with open(AUTOSTART, "w") as f:
                f.write("[Desktop Entry]\nType=Application\nName=Awake\n"
                        "Comment=Keep the screen on\n"
                        f"Exec={exe}\nIcon={ICON_ON}\nX-GNOME-Autostart-enabled=true\n")
        else:
            try:
                os.remove(AUTOSTART)
            except OSError:
                pass

    def quit(self):
        self.keeper.stop()
        self.on_quit()


def main():
    args = sys.argv[1:]
    start_active = True if "--on" in args else (False if "--off" in args else None)

    app = Gtk.Application(application_id="io.github.awake.tray",
                          flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
    state = {}

    def on_cmdline(application, cmdline):
        argv = cmdline.get_arguments()[1:]
        tray = state.get("tray")
        if tray is None:
            application.hold()
            tray = state["tray"] = AwakeTray(start_active, on_quit=shutdown)
        elif "--on" in argv:
            tray.set_manual(True)
        elif "--off" in argv:
            tray.set_manual(False)
        else:
            tray.toggle()  # launching it again from the menu toggles it
        return 0

    app.connect("command-line", on_cmdline)

    def shutdown(*_):
        tray = state.get("tray")
        if tray:
            tray.keeper.stop()
        app.quit()
        return False

    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, sig, shutdown)
    app.connect("shutdown", lambda *_: state.get("tray") and state["tray"].keeper.stop())
    return app.run(sys.argv)


if __name__ == "__main__":
    sys.exit(main())
