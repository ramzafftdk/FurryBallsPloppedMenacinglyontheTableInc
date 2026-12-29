"""Small UI helpers shared by the pages."""

from __future__ import annotations

import threading
import traceback

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gio, GLib, Gtk  # noqa: E402


def run_async(fn, *args, on_done=None, on_error=None):
    """Run fn(*args) on a worker thread; deliver the result/exception on the GTK main thread."""

    def worker():
        try:
            result = fn(*args)
        except Exception as e:  # noqa: BLE001 - reported to the UI
            if not on_error:
                traceback.print_exc()
            else:
                GLib.idle_add(_call, on_error, e)
            return
        if on_done:
            GLib.idle_add(_call, on_done, result)

    t = threading.Thread(target=worker, daemon=True)
    t.start()
    return t


def _call(fn, value):
    fn(value)
    return False


def icon_button(icon: str, tooltip: str, callback, css: str | None = None) -> Gtk.Button:
    btn = Gtk.Button(icon_name=icon, tooltip_text=tooltip, valign=Gtk.Align.CENTER)
    if css:
        btn.add_css_class(css)
    btn.connect("clicked", lambda *_: callback())
    return btn


def open_path(parent: Gtk.Window, path: str):
    Gtk.FileLauncher.new(Gio.File.new_for_path(path)).launch(parent, None, None)


def show_in_folder(parent: Gtk.Window, path: str):
    Gtk.FileLauncher.new(Gio.File.new_for_path(path)).open_containing_folder(parent, None, None)


def escape(text: str) -> str:
    return GLib.markup_escape_text(text or "")
