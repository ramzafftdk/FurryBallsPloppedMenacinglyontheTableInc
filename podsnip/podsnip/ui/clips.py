"""All clips across the library."""

from __future__ import annotations

import os

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # noqa: E402

from ..clipper import PRESETS  # noqa: E402
from ..util import format_time  # noqa: E402
from .common import escape, icon_button, open_path, show_in_folder  # noqa: E402


class ClipsPage(Gtk.Box):
    def __init__(self, win):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.win = win
        self.lib = win.lib
        self.stack = Gtk.Stack(vexpand=True)
        self.append(self.stack)
        scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        clamp = Adw.Clamp(maximum_size=900, margin_top=16, margin_bottom=16, margin_start=16, margin_end=16)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        head = Gtk.Box(spacing=8)
        self.heading = Gtk.Label(xalign=0, hexpand=True, css_classes=["title-2"])
        head.append(self.heading)
        head.append(icon_button("folder-open-symbolic", "Open the clips folder",
                                lambda: self._open_folder()))
        box.append(head)
        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])
        box.append(self.list)
        clamp.set_child(box)
        scroller.set_child(clamp)
        self.stack.add_named(scroller, "list")
        self.stack.add_named(Adw.StatusPage(icon_name="edit-cut-symbolic", title="No Clips Yet",
                                            description="Clips you export or mark in the editor show up here."),
                             "empty")
        self.refresh()

    def _open_folder(self):
        folder = self.win.settings.clips_dir
        folder.mkdir(parents=True, exist_ok=True)
        open_path(self.win, str(folder))

    def refresh(self):
        self.list.remove_all()
        clips = self.lib.list_clips()
        exported = sum(1 for c in clips if c["output_path"] and os.path.exists(c["output_path"]))
        self.heading.set_text(f"{len(clips)} clip{'s' if len(clips) != 1 else ''} · {exported} exported")
        for c in clips:
            preset = PRESETS.get(c["preset"] or "")
            exists = bool(c["output_path"]) and os.path.exists(c["output_path"])
            bits = [c.get("show_title") or "", c.get("episode_title") or "(episode removed)",
                    f"{format_time(c['start'], 0)}–{format_time(c['end'], 0)} ({format_time(c['end'] - c['start'], 1)})"]
            if preset:
                bits.append(preset.label.split(" ·")[0])
            if not exists:
                bits.append("marker only" if not c["output_path"] else "file missing")
            row = Adw.ActionRow(title=escape(c["title"] or "Untitled clip"), subtitle=escape("  ·  ".join(b for b in bits if b)),
                                activatable=bool(c["episode_id"]))
            row.set_subtitle_lines(2)
            row.add_prefix(Gtk.Image(icon_name="emblem-ok-symbolic" if exists else "bookmark-new-symbolic",
                                     css_classes=["success"] if exists else ["dim-label"]))
            if exists:
                row.add_suffix(icon_button("media-playback-start-symbolic", "Play the clip",
                                           lambda p=c["output_path"]: open_path(self.win, p), css="flat"))
                row.add_suffix(icon_button("folder-open-symbolic", "Show in folder",
                                           lambda p=c["output_path"]: show_in_folder(self.win, p), css="flat"))
            if c["episode_id"]:
                row.add_suffix(icon_button("document-edit-symbolic", "Open in the editor",
                                           lambda c=c: self.win.open_episode(c["episode_id"], clip=c), css="flat"))
                row.connect("activated", lambda _r, c=c: self.win.open_episode(c["episode_id"], clip=c))
            row.add_suffix(icon_button("user-trash-symbolic", "Remove…", lambda c=c: self._remove(c), css="flat"))
            self.list.append(row)
        self.stack.set_visible_child_name("list" if clips else "empty")

    def _remove(self, clip):
        exists = bool(clip["output_path"]) and os.path.exists(clip["output_path"])
        dlg = Adw.AlertDialog(heading="Remove this clip?",
                              body=f"“{clip['title']}” will be removed from the list." +
                                   (f"\n\nThe exported file is:\n{clip['output_path']}" if exists else ""))
        dlg.add_response("cancel", "Cancel")
        dlg.add_response("remove", "Remove from List")
        if exists:
            dlg.add_response("delete", "Delete File Too")
            dlg.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
        dlg.set_default_response("cancel")

        def on_response(_d, response):
            if response == "cancel":
                return
            if response == "delete":
                try:
                    os.remove(clip["output_path"])
                    srt = os.path.splitext(clip["output_path"])[0] + ".srt"
                    if os.path.exists(srt):
                        os.remove(srt)
                except OSError as e:
                    self.win.toast(f"Couldn't delete the file: {e}")
                    return
            self.lib.delete_clip(clip["id"])
            self.win.clips_changed()

        dlg.connect("response", on_response)
        dlg.present(self.win)
