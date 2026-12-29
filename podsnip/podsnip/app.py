"""Application and main window."""

from __future__ import annotations

import hashlib
import os
import sys
from datetime import datetime
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

from . import feeds, media, transcript  # noqa: E402
from .db import Library  # noqa: E402
from .ui.clips import ClipsPage  # noqa: E402
from .ui.common import escape, open_path, run_async, show_in_folder  # noqa: E402
from .ui.editor import EditorPage  # noqa: E402
from .ui.batch import TranscriptionQueue  # noqa: E402
from .ui.downloads import MAX_PARALLEL, DownloadManager  # noqa: E402
from .ui.finder import ArchiveFinder  # noqa: E402
from .ui.library import LibraryPage  # noqa: E402
from .util import (APP_ID, APP_NAME, CACHE_DIR, DATA_DIR, DB_PATH, MEDIA_EXTENSIONS, VERSION, Settings,  # noqa: E402
                   ensure_dirs, format_duration, free_space, human_size)

SHORTCUTS = [
    ("Space / K", "Play or pause"),
    ("I / O", "Set clip IN / OUT at the playhead"),
    ("P", "Preview the clip"),
    ("[ / ]", "Jump to clip IN / OUT"),
    ("← / →", "Seek 1 second (Shift: 5 seconds)"),
    (", / .", "Step 0.1 second"),
    ("J / L", "Seek 5 seconds"),
    ("+ / − / 0", "Zoom timeline in / out / whole episode"),
    ("Esc", "Clear the clip selection"),
    ("Enter", "Clip the selected transcript lines"),
    ("Ctrl+F", "Find a quote in the transcript"),
    ("Ctrl+S", "Save clip marker"),
    ("Ctrl+E", "Export clip"),
    ("Ctrl+O", "Open a file to clip"),
    ("Ctrl+I", "Import files into the library"),
    ("Ctrl+N", "Add a podcast feed"),
]

WHISPER_MODELS = ["tiny", "base", "small", "medium", "large-v3", "tiny.en", "base.en", "small.en"]


class Window(Adw.ApplicationWindow):
    def __init__(self, app: "Application"):
        super().__init__(application=app, title=APP_NAME, default_width=1380, default_height=900)
        self.lib: Library = app.lib
        self.settings: Settings = app.settings
        self.dl = DownloadManager(self)
        self.downloads: dict[int, dict] = self.dl.active          # downloads in progress
        self.download_listeners: list = self.dl.listeners
        self.exporters: set = set()
        self._image_cache: dict[str, Gdk.Texture | None] = {}
        self._dirty = {"library": False, "clips": False}

        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()
        self.view_stack = Adw.ViewStack()
        header.set_title_widget(Adw.ViewSwitcher(stack=self.view_stack, policy=Adw.ViewSwitcherPolicy.WIDE))
        add_menu = Gio.Menu()
        add_menu.append("Open a File to Clip…", "win.open-file")
        add_menu.append("Import Files into Library…", "win.import-files")
        add_menu.append("Add Podcast Feed…", "win.add-feed")
        header.pack_start(Gtk.MenuButton(icon_name="list-add-symbolic", menu_model=add_menu, tooltip_text="Add"))
        main_menu = Gio.Menu()
        main_menu.append("Preferences", "win.preferences")
        main_menu.append("Keyboard Shortcuts", "win.shortcuts")
        main_menu.append(f"About {APP_NAME}", "win.about")
        header.pack_end(Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=main_menu, primary=True,
                                       tooltip_text="Main menu"))
        toolbar.add_top_bar(header)
        self.toasts = Adw.ToastOverlay()
        self.toasts.set_child(self.view_stack)
        toolbar.set_content(self.toasts)
        self.set_content(toolbar)

        self._install_actions()
        self.transcriber = TranscriptionQueue(self)
        self.finder = ArchiveFinder(self)
        self.library_page = LibraryPage(self)
        self.editor_page = EditorPage(self)
        self.clips_page = ClipsPage(self)
        self.view_stack.add_titled_with_icon(self.library_page, "library", "Library", "view-list-symbolic")
        self.view_stack.add_titled_with_icon(self.editor_page, "editor", "Editor", "edit-cut-symbolic")
        self.view_stack.add_titled_with_icon(self.clips_page, "clips", "Clips", "folder-videos-symbolic")
        self.view_stack.connect("notify::visible-child-name", self._on_page_changed)
        GLib.idle_add(self.dl.resume_saved)          # carry on with downloads from last time
        GLib.idle_add(self.transcriber.resume_saved)  # ...and with Transcribe All

        keys = Gtk.EventControllerKey()
        keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self._on_key)
        self.add_controller(keys)
        drop = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        drop.connect("drop", self._on_drop)
        self.add_controller(drop)
        self.connect("close-request", self._on_close)

        problem = media.check_tools()
        if problem:
            GLib.idle_add(lambda: (self._alert("ffmpeg is required", problem), False)[1])

    # ================================================================== actions
    def _install_actions(self):
        simple = {
            "open-file": self.open_file_dialog, "import-files": self.import_files_dialog,
            "add-feed": self.add_feed_dialog, "preferences": self.show_preferences,
            "shortcuts": self.show_shortcuts, "about": self.show_about,
        }
        for name, cb in simple.items():
            act = Gio.SimpleAction.new(name, None)
            act.connect("activate", lambda *_a, f=cb: f())
            self.add_action(act)
        per_episode = {
            "episode-open": lambda i: self.open_episode(i),
            "episode-download": lambda i: self.download_episode(i),
            "episode-reveal": self._reveal_episode,
            "episode-details": self.show_episode_details,
            "episode-fetch-transcript": self._fetch_episode_transcript,
            "episode-import-transcript": self._import_episode_transcript,
            "episode-delete": self.delete_episode_dialog,
        }
        for name, cb in per_episode.items():
            act = Gio.SimpleAction.new(name, GLib.VariantType.new("x"))
            act.connect("activate", lambda _a, param, f=cb: f(param.get_int64()))
            self.add_action(act)

    # ================================================================== notifications
    def toast(self, message: str, timeout: int = 4) -> Adw.Toast:
        t = Adw.Toast(title=escape(message), timeout=timeout)
        self.toasts.add_toast(t)
        return t

    def busy_toast(self, message: str) -> Adw.Toast:
        """A toast that stays until the work it describes finishes (call .dismiss())."""
        return self.toast(message, timeout=0)

    def toast_file(self, message: str, path: str):
        t = Adw.Toast(title=escape(message), timeout=8, button_label="Open")
        t.connect("button-clicked", lambda *_: open_path(self, path))
        self.toasts.add_toast(t)

    def _alert(self, heading: str, body: str):
        dlg = Adw.AlertDialog(heading=heading, body=body)
        dlg.add_response("ok", "OK")
        dlg.present(self)

    def library_changed(self, select: int | None = None):
        if select is not None or self.view_stack.get_visible_child_name() == "library":
            self.library_page.refresh(select)
        else:
            self._dirty["library"] = True
        self.editor_page.reload_episode_record()

    def clips_changed(self):
        self._dirty["library"] = True
        if self.view_stack.get_visible_child_name() == "clips":
            self.clips_page.refresh()
        else:
            self._dirty["clips"] = True

    def _on_page_changed(self, *_):
        name = self.view_stack.get_visible_child_name()
        if self._dirty.get(name):
            self._dirty[name] = False
            (self.library_page if name == "library" else self.clips_page).refresh()

    # ================================================================== keyboard / dnd / close
    def _on_key(self, _ctrl, keyval, _keycode, state):
        if self.view_stack.get_visible_child_name() != "editor":
            return False
        focus = self.get_focus()
        if focus is not None and (focus.get_ancestor(Adw.Dialog) or focus.get_ancestor(Gtk.Popover)):
            return False
        ctrl = bool(state & Gdk.ModifierType.CONTROL_MASK)
        typing = focus is not None and (isinstance(focus, (Gtk.Text, Gtk.TextView)) or focus.get_ancestor(Gtk.Text))
        if typing and not ctrl:
            if keyval == Gdk.KEY_Escape:
                self.editor_page.timeline.grab_focus()
                self.set_focus(None)
                return True
            return False
        return self.editor_page.handle_key(keyval, state)

    def _on_drop(self, _target, value, _x, _y):
        paths = [f.get_path() for f in value.get_files() if f.get_path()]
        if paths:
            self.import_paths(paths, None, open_first=len(paths) == 1)
            return True
        return False

    def register_exporter(self, exporter):
        self.exporters.add(exporter)

    def unregister_exporter(self, exporter):
        self.exporters.discard(exporter)

    def _on_close(self, *_):
        self.editor_page.player.stop()
        for e in list(self.exporters):
            e.cancel()
        self.dl.shutdown()
        self.finder.shutdown()
        self.transcriber.shutdown()
        eid = self.editor_page.save_transcription_progress()
        if eid is not None:                          # the editor was transcribing: finish it next time
            self.lib.queue_transcriptions([eid], front=True)
        return False

    # ================================================================== episodes
    def open_episode(self, episode_id: int, at=None, rng=None, clip=None):
        ep = self.lib.get_episode(episode_id)
        if not ep:
            self.toast("That episode is no longer in the library.")
            return
        if not ep["file_path"] or not os.path.exists(ep["file_path"]):
            if ep["media_url"]:
                if self.dl.state(episode_id) != "active":
                    self.toast("Downloading the episode first — it opens when ready.")
                self.download_episode(episode_id, open_after={"at": at, "rng": rng, "clip": clip})
            else:
                self.toast("The media file for this episode is missing.")
            return
        if self.editor_page.load_episode(ep, at=at, rng=rng, clip=clip):
            self.view_stack.set_visible_child_name("editor")

    def download_episode(self, episode_id: int, open_after: dict | None = None):
        self.dl.request(episode_id, open_after)

    def _reveal_episode(self, episode_id):
        ep = self.lib.get_episode(episode_id)
        if ep and ep["file_path"] and os.path.exists(ep["file_path"]):
            show_in_folder(self, ep["file_path"])

    def _fetch_episode_transcript(self, episode_id):
        ep = self.lib.get_episode(episode_id)
        if not ep or not ep["transcript_url"]:
            return
        busy = self.busy_toast("Fetching transcript…")

        def work():
            data = feeds.fetch_bytes(ep["transcript_url"])
            segs = transcript.parse_transcript(data, ep["transcript_type"] or ep["transcript_url"])
            if not segs:
                raise transcript.TranscriptError("the transcript is empty")
            return self.lib.set_segments(episode_id, segs)

        def done(n):
            busy.dismiss()
            self.toast(f"Transcript added to “{ep['title']}” ({n} lines).")
            self.library_changed()
            if self.editor_page.episode and self.editor_page.episode["id"] == episode_id:
                self.editor_page._load_transcript()

        run_async(work, on_done=done,
                  on_error=lambda e: (busy.dismiss(), self.toast(f"Couldn't fetch transcript: {e}")))

    def _import_episode_transcript(self, episode_id):
        self.open_episode(episode_id)
        if self.editor_page.episode and self.editor_page.episode["id"] == episode_id:
            self.editor_page.import_transcript()

    def show_episode_details(self, episode_id):
        ep = self.lib.get_episode(episode_id)
        if not ep:
            return
        lines = [f"<b>{escape(ep['show_title'])}</b>"]
        meta = [ep["pub_date"][:10] if ep["pub_date"] else "", format_duration(ep["duration"]),
                "video" if ep["has_video"] else "audio", "has transcript" if ep["has_transcript"] else "no transcript",
                f"{ep['clip_count']} clips" if ep["clip_count"] else ""]
        lines.append(escape("  ·  ".join(m for m in meta if m)))
        if ep["file_path"]:
            lines.append(f"<small>File: {escape(ep['file_path'])}</small>")
        elif ep["media_url"]:
            lines.append(f"<small>Not downloaded: {escape(ep['media_url'])}</small>")
        if ep["archive_source"]:
            lines.append(f"<small>Not in the feed any more. Recovered from: {escape(ep['archive_source'])}"
                         + (f" ({escape(ep['archive_page'])})" if ep["archive_page"] else "") + "</small>")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.append(Gtk.Label(label="\n".join(lines), use_markup=True, wrap=True, xalign=0, selectable=True))
        if ep["description"]:
            desc_scroll = Gtk.ScrolledWindow(min_content_height=80, max_content_height=220, propagate_natural_height=True)
            desc_scroll.set_child(Gtk.Label(label=ep["description"][:6000], wrap=True, xalign=0, selectable=True,
                                            css_classes=["dim-label"]))
            box.append(desc_scroll)
        box.append(Gtk.Label(label="Your notes", xalign=0, css_classes=["heading"]))
        notes = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, top_margin=6, bottom_margin=6, left_margin=6,
                             right_margin=6)
        notes.get_buffer().set_text(ep["notes"] or "")
        notes_scroll = Gtk.ScrolledWindow(min_content_height=90, css_classes=["card"])
        notes_scroll.set_child(notes)
        box.append(notes_scroll)
        dlg = Adw.AlertDialog(heading=ep["title"])
        dlg.set_extra_child(box)
        dlg.add_response("close", "Close")
        dlg.add_response("save", "Save Notes")
        dlg.set_response_appearance("save", Adw.ResponseAppearance.SUGGESTED)

        def on_response(_d, response):
            if response == "save":
                buf = notes.get_buffer()
                self.lib.update_episode(episode_id, notes=buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False))

        dlg.connect("response", on_response)
        dlg.present(self)

    def delete_episode_dialog(self, episode_id):
        ep = self.lib.get_episode(episode_id)
        if not ep:
            return
        ours = bool(ep["file_path"]) and os.path.exists(ep["file_path"]) and \
            Path(ep["file_path"]).resolve().is_relative_to(self.settings.media_dir.resolve())
        dlg = Adw.AlertDialog(heading=f"Remove “{ep['title']}”?",
                              body="Its transcript and clip markers are removed from the library. Exported clips "
                                   "are kept." + ("" if ours else " The media file stays on disk."))
        dlg.add_response("cancel", "Cancel")
        dlg.add_response("remove", "Remove")
        dlg.set_response_appearance("remove", Adw.ResponseAppearance.DESTRUCTIVE)
        if ours:
            dlg.add_response("purge", "Remove and Delete Download")
            dlg.set_response_appearance("purge", Adw.ResponseAppearance.DESTRUCTIVE)
        dlg.set_default_response("cancel")

        def on_response(_d, response):
            if response not in ("remove", "purge"):
                return
            if self.editor_page.episode and self.editor_page.episode["id"] == episode_id:
                self.editor_page.close_episode()
            if response == "purge":
                try:
                    os.remove(ep["file_path"])
                except OSError as e:
                    self.toast(f"Couldn't delete the file: {e}")
            self.lib.delete_episode(episode_id)
            self.library_changed()
            self.clips_changed()

        dlg.connect("response", on_response)
        dlg.present(self)

    # ================================================================== feeds
    def add_feed_dialog(self):
        entry = Gtk.Entry(placeholder_text="https://example.com/podcast/feed.xml", activates_default=True,
                          input_purpose=Gtk.InputPurpose.URL)
        dlg = Adw.AlertDialog(heading="Add a Podcast",
                              body="Paste the podcast's RSS feed address. You'll usually find it on the show's "
                                   "website, or under “Copy RSS link” in a podcast app.")
        dlg.set_extra_child(entry)
        dlg.add_response("cancel", "Cancel")
        dlg.add_response("add", "Add Podcast")
        dlg.set_response_appearance("add", Adw.ResponseAppearance.SUGGESTED)
        dlg.set_default_response("add")
        dlg.set_close_response("cancel")
        dlg.connect("response", lambda _d, r: r == "add" and entry.get_text().strip() and
                    self.subscribe(entry.get_text().strip()))
        dlg.present(self)
        entry.grab_focus()

    def subscribe(self, url: str):
        if "://" not in url:
            url = "https://" + url
        existing = self.lib.find_show(feed_url=url)
        if existing:
            self.view_stack.set_visible_child_name("library")
            self.library_changed(select=existing["id"])
            self.toast(f"“{existing['title']}” is already in your library.")
            return
        busy = self.busy_toast("Fetching the feed…")

        def work():
            data = feeds.fetch_feed(url)
            show_id = self.lib.add_show(data["title"], url, author=data["author"], description=data["description"],
                                        image_url=data["image_url"], link=data["link"],
                                        last_refreshed=datetime.now().isoformat(timespec="seconds"))
            new = self.lib.sync_feed(show_id, data["episodes"])
            return show_id, data["title"], new

        def done(res):
            busy.dismiss()
            show_id, title, n = res
            self.view_stack.set_visible_child_name("library")
            self.library_changed(select=show_id)
            self.toast(f"Added “{title}” with {n} episodes.")

        run_async(work, on_done=done, on_error=lambda e: (busy.dismiss(), self.toast(str(e), timeout=8)))

    def refresh_feed(self, show_id: int):
        show = self.lib.get_show(show_id)
        if not show or not show["feed_url"]:
            return
        busy = self.busy_toast(f"Checking “{show['title']}” for new episodes…")

        def work():
            return self._sync_feed(show)

        def done(counts):
            new, removed = counts
            busy.dismiss()
            self.library_changed(select=show_id)
            msg = f"{new} new episode{'s' if new != 1 else ''}." if new else "No new episodes."
            if removed:
                msg += (f" {removed} episode{'s were' if removed != 1 else ' was'} deleted from the feed: "
                        "see the Missing filter.")
            self.toast(msg, timeout=8 if removed else 4)

        run_async(work, on_done=done, on_error=lambda e: (busy.dismiss(), self.toast(str(e), timeout=8)))

    def _sync_feed(self, show: dict) -> tuple[int, int]:
        """Worker thread: fetch a show's feed and store what changed.
        Returns (new episodes, episodes newly deleted from the feed)."""
        data = feeds.fetch_feed(show["feed_url"])
        self.lib.update_show(show["id"], title=data["title"], author=data["author"],
                             description=data["description"], image_url=data["image_url"] or show["image_url"],
                             link=data["link"], last_refreshed=datetime.now().isoformat(timespec="seconds"))
        return self.lib.sync_feed_counts(show["id"], data["episodes"])

    # ================================================================== download all
    def download_all(self, show_id: int):
        """Check the feed (new episodes, file sizes), then confirm with a size estimate and queue them."""
        show = self.lib.get_show(show_id)
        if not show or not show["feed_url"]:
            return
        busy = self.busy_toast(f"Checking “{show['title']}” for episodes and their sizes…")

        def done(_n):
            busy.dismiss()
            self.library_changed(select=show_id)
            self._confirm_download_all(show_id)

        def failed(e):
            busy.dismiss()
            self.toast(f"Couldn't check the feed ({e}). Using what Podsnip already knows.", timeout=6)
            self._confirm_download_all(show_id)

        run_async(self._sync_feed, show, on_done=done, on_error=failed)

    def download_all_plan(self, show_id: int, include_queued: bool = False,
                          episodes: list[dict] | None = None) -> tuple[list[dict], int, int]:
        """Episodes of a show that Download All would fetch (with include_queued: everything not on
        disk yet), their estimated total size, and how many of those sizes are estimates.
        Pass the show's episodes if you already have them."""
        eps = self.lib.list_episodes(show_id) if episodes is None else episodes
        todo = [e for e in eps if e["media_url"] and (include_queued or self.dl.state(e["id"]) is None)
                and not (e["file_path"] and os.path.exists(e["file_path"]))]
        total, estimated = feeds.estimate_download_size(todo, eps)
        return todo, total, estimated

    def _confirm_download_all(self, show_id: int):
        show = self.lib.get_show(show_id)
        if not show:
            return
        todo, total, estimated = self.download_all_plan(show_id)
        if not todo:
            self.toast("Every episode of this show is already downloaded or on its way.")
            return
        n = len(todo)
        free = free_space(self.settings.media_dir)
        lines = [f"“{show['title']}”: about {human_size(total)} on disk."]
        if estimated == n:
            lines.append("The feed doesn't list file sizes, so this is estimated from the episodes' lengths.")
        elif estimated:
            lines.append(f"The feed doesn't list sizes for {estimated} of them, so part of this is estimated "
                         "from their lengths.")
        too_big = free is not None and total > free
        if free is not None:
            lines.append(f"You have {human_size(free)} free on that disk.")
        if too_big:
            lines.append("That's more than the free space: the disk would fill up before they're all "
                         "downloaded. If that happens, Podsnip pauses the downloads.")
        lines.append(f"They download {MAX_PARALLEL} at a time in the background, newest first. If you close "
                     "Podsnip, they continue where they left off the next time you open it.")
        dlg = Adw.AlertDialog(heading=f"Download {n} Episode{'s' if n != 1 else ''}?", body="\n\n".join(lines))
        dlg.add_response("cancel", "Cancel")
        dlg.add_response("download", "Download All")
        dlg.set_response_appearance("download", Adw.ResponseAppearance.DESTRUCTIVE if too_big
                                    else Adw.ResponseAppearance.SUGGESTED)
        dlg.set_default_response("cancel" if too_big else "download")

        def on_response(_d, response):
            if response == "download":
                # re-check: things may have changed while the dialog was open
                self.dl.queue([e["id"] for e in self.download_all_plan(show_id)[0]])

        dlg.connect("response", on_response)
        dlg.present(self)

    def load_show_image(self, url: str, callback):
        if not url:
            callback(None)
            return
        if url in self._image_cache:
            callback(self._image_cache[url])
            return

        def work():
            target = CACHE_DIR / "images" / (hashlib.sha1(url.encode()).hexdigest() + ".img")
            if not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(feeds.fetch_bytes(url, max_bytes=15 * 1024 * 1024))
            return str(target)

        def done(path):
            try:
                tex = Gdk.Texture.new_from_filename(path)
            except GLib.Error:
                tex = None
            self._image_cache[url] = tex
            callback(tex)

        run_async(work, on_done=done, on_error=lambda e: callback(None))

    # ================================================================== files
    def _media_filters(self) -> Gio.ListStore:
        store = Gio.ListStore.new(Gtk.FileFilter)
        f = Gtk.FileFilter(name="Audio and video")
        f.add_mime_type("audio/*")
        f.add_mime_type("video/*")
        for ext in MEDIA_EXTENSIONS:
            f.add_suffix(ext.lstrip("."))
        store.append(f)
        every = Gtk.FileFilter(name="All files")
        every.add_pattern("*")
        store.append(every)
        return store

    def open_file_dialog(self):
        dlg = Gtk.FileDialog(title="Open a File to Clip", filters=self._media_filters())

        def chosen(d, res):
            try:
                gfile = d.open_finish(res)
            except GLib.Error:
                return
            if gfile and gfile.get_path():
                self.import_paths([gfile.get_path()], None, open_first=True)

        dlg.open(self, None, chosen)

    def import_files_dialog(self):
        dlg = Gtk.FileDialog(title="Import Audio or Video Files", filters=self._media_filters())

        def chosen(d, res):
            try:
                files = d.open_multiple_finish(res)
            except GLib.Error:
                return
            paths = [files.get_item(i).get_path() for i in range(files.get_n_items()) if files.get_item(i).get_path()]
            if paths:
                self._choose_show_for_import(paths)

        dlg.open_multiple(self, None, chosen)

    def _choose_show_for_import(self, paths: list[str]):
        local = [s for s in self.lib.list_shows() if not s["feed_url"]]
        names = [s["title"] for s in local] + ["New show…"]
        dropdown = Gtk.DropDown.new_from_strings(names)
        entry = Gtk.Entry(placeholder_text="Name of the new show", text="" if local else "My Files")
        current = self.library_page.show_id
        idx = next((i for i, s in enumerate(local) if s["id"] == current), 0 if local else len(local))
        dropdown.set_selected(idx)
        entry.set_visible(idx == len(local))
        dropdown.connect("notify::selected", lambda d, _p: entry.set_visible(d.get_selected() == len(local)))
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.append(dropdown)
        box.append(entry)
        n = len(paths)
        dlg = Adw.AlertDialog(heading=f"Import {n} File{'s' if n != 1 else ''}",
                              body="Which show should they go in? Files stay where they are on disk.")
        dlg.set_extra_child(box)
        dlg.add_response("cancel", "Cancel")
        dlg.add_response("import", "Import")
        dlg.set_response_appearance("import", Adw.ResponseAppearance.SUGGESTED)
        dlg.set_default_response("import")

        def on_response(_d, response):
            if response != "import":
                return
            sel = dropdown.get_selected()
            if sel < len(local):
                show_id = local[sel]["id"]
            else:
                show_id = self.lib.get_or_create_local_show(entry.get_text().strip() or "My Files")
            self.import_paths(paths, show_id)

        dlg.connect("response", on_response)
        dlg.present(self)

    def import_paths(self, paths: list[str], show_id: int | None, open_first: bool = False):
        paths = [p for p in paths if os.path.isfile(p)]
        if not paths:
            self.toast("Nothing to import.")
            return
        busy = self.busy_toast(f"Importing {len(paths)} files…") if len(paths) > 1 else None

        def work():
            sid = show_id or self.lib.get_or_create_local_show("My Files")
            added, failed = [], []
            for p in paths:
                p = os.path.abspath(p)
                existing = self.lib.find_episode_by_file(p)
                if existing:
                    added.append(existing["id"])
                    continue
                try:
                    info = media.probe(p)
                except media.MediaError:
                    failed.append(os.path.basename(p))
                    continue
                date = datetime.fromtimestamp(os.path.getmtime(p)).isoformat(timespec="seconds")
                title = info.title.strip() or Path(p).stem
                added.append(self.lib.add_local_episode(sid, title, p, info.duration, info.has_video, date))
            return sid, added, failed

        def done(res):
            if busy:
                busy.dismiss()
            sid, added, failed = res
            self.library_changed(select=None if open_first else sid)
            if failed:
                self.toast(f"Not a playable media file: {', '.join(failed[:3])}" + ("…" if len(failed) > 3 else ""),
                           timeout=8)
            if open_first and added:
                self.open_episode(added[0])
            elif added:
                self.view_stack.set_visible_child_name("library")
                self.toast(f"Imported {len(added)} file{'s' if len(added) != 1 else ''}.")

        run_async(work, on_done=done,
                  on_error=lambda e: (busy and busy.dismiss(), self.toast(f"Import failed: {e}")))

    # ================================================================== dialogs
    def show_transcription_help(self):
        venv = DATA_DIR / "venv"
        body = (
            "No speech-to-text engine is installed, so transcripts can't be generated automatically yet. "
            "You can still import SRT/VTT/JSON transcripts, or fetch them from feeds that publish them.\n\n"
            "<b>Option 1 — faster-whisper (recommended, runs offline):</b>\n"
            f"<tt>python3 -m venv --system-site-packages {escape(str(venv))}\n"
            f"{escape(str(venv))}/bin/pip install faster-whisper</tt>\n"
            "Then restart Podsnip with the <tt>podsnip</tt> launcher — it uses that environment automatically. "
            "The model you pick in Preferences is downloaded the first time you transcribe.\n\n"
            "<b>Option 2 — whisper.cpp:</b> build it, put <tt>whisper-cli</tt> on your PATH, download a "
            "ggml model file and choose it in Preferences → Transcription.")
        dlg = Adw.AlertDialog(heading="Automatic Transcription", body=body, body_use_markup=True)
        dlg.add_response("ok", "OK")
        dlg.present(self)

    def show_shortcuts(self):
        grid = Gtk.Grid(column_spacing=18, row_spacing=6)
        for i, (keys, what) in enumerate(SHORTCUTS):
            grid.attach(Gtk.Label(label=keys, xalign=1, css_classes=["timecode", "dim-label"]), 0, i, 1, 1)
            grid.attach(Gtk.Label(label=what, xalign=0), 1, i, 1, 1)
        dlg = Adw.AlertDialog(heading="Keyboard Shortcuts", body="In the editor:")
        dlg.set_extra_child(grid)
        dlg.add_response("ok", "Close")
        dlg.present(self)

    def show_about(self):
        about = Adw.AboutDialog(application_name=APP_NAME, version=VERSION, application_icon=APP_ID,
                                comments="Catalog podcasts and episodes, find the moment, and cut it into a "
                                         "short clip that's ready to share.",
                                license_type=Gtk.License.MIT_X11)
        about.present(self)

    def show_preferences(self):
        s = self.settings
        dlg = Adw.PreferencesDialog(title="Preferences")
        page = Adw.PreferencesPage(title="General", icon_name="preferences-system-symbolic")
        dlg.add(page)

        folders = Adw.PreferencesGroup(title="Folders")
        page.add(folders)

        def folder_row(title, key, getter):
            row = Adw.ActionRow(title=title, subtitle=escape(str(getter())))
            btn = Gtk.Button(icon_name="folder-open-symbolic", valign=Gtk.Align.CENTER, css_classes=["flat"],
                             tooltip_text="Choose folder")

            def pick(*_):
                fd = Gtk.FileDialog(title=title)

                def chosen(d, res):
                    try:
                        f = d.select_folder_finish(res)
                    except GLib.Error:
                        return
                    if f and f.get_path():
                        s[key] = f.get_path()
                        row.set_subtitle(escape(f.get_path()))

                fd.select_folder(self, None, chosen)

            btn.connect("clicked", pick)
            row.add_suffix(btn)
            row.set_activatable_widget(btn)
            return row

        folders.add(folder_row("Exported clips", "clips_dir", lambda: s.clips_dir))
        folders.add(folder_row("Downloaded episodes", "media_dir", lambda: s.media_dir))

        clips = Adw.PreferencesGroup(title="Clips")
        page.add(clips)
        size = Adw.SpinRow.new_with_range(0, 200, 2)
        size.set_title("Caption size")
        size.set_subtitle("Pixels; 0 picks a size that suits the format")
        size.set_value(int(s["caption_size"] or 0))
        size.connect("notify::value", lambda r, _p: s.__setitem__("caption_size", int(r.get_value())))
        clips.add(size)
        upper = Adw.SwitchRow(title="Uppercase captions", active=bool(s["caption_uppercase"]))
        upper.connect("notify::active", lambda r, _p: s.__setitem__("caption_uppercase", r.get_active()))
        clips.add(upper)
        srt = Adw.SwitchRow(title="Save captions as .srt", subtitle="Next to each exported clip, for platforms "
                                                                    "that take caption files",
                            active=bool(s["save_srt"]))
        srt.connect("notify::active", lambda r, _p: s.__setitem__("save_srt", r.get_active()))
        clips.add(srt)
        fade = Adw.SpinRow.new_with_range(0.05, 3.0, 0.05)
        fade.set_title("Fade length (seconds)")
        fade.set_digits(2)
        fade.set_value(float(s["fade"]) or 0.25)
        fade.connect("notify::value", lambda r, _p: s.__setitem__("fade", round(r.get_value(), 2)))
        clips.add(fade)
        for key, title in (("pad_before", "Lead-in before a transcript line"),
                           ("pad_after", "Tail after a transcript line")):
            row = Adw.SpinRow.new_with_range(0, 5, 0.1)
            row.set_title(f"{title} (seconds)")
            row.set_digits(1)
            row.set_value(float(s[key]))
            row.connect("notify::value", lambda r, _p, k=key: s.__setitem__(k, round(r.get_value(), 2)))
            clips.add(row)

        backends = transcript.available_backends()
        stt = Adw.PreferencesGroup(title="Transcription",
                                   description=("Installed: " + ", ".join(backends.values())) if backends else
                                   "No speech-to-text engine installed — see Editor → Transcript → "
                                   "Transcribe Automatically for setup steps.")
        page.add(stt)
        engine_ids = ["auto", *backends]
        engine = Adw.ComboRow(title="Engine", model=Gtk.StringList.new(
            ["Automatic", *backends.values()]))
        engine.set_selected(engine_ids.index(s["whisper_backend"]) if s["whisper_backend"] in engine_ids else 0)
        engine.connect("notify::selected", lambda r, _p: s.__setitem__("whisper_backend", engine_ids[r.get_selected()]))
        stt.add(engine)
        model = Adw.ComboRow(title="Whisper model", subtitle="Bigger is more accurate but slower",
                             model=Gtk.StringList.new(WHISPER_MODELS))
        model.set_selected(WHISPER_MODELS.index(s["whisper_model"]) if s["whisper_model"] in WHISPER_MODELS else 1)
        model.connect("notify::selected", lambda r, _p: s.__setitem__("whisper_model", WHISPER_MODELS[r.get_selected()]))
        stt.add(model)
        cpp = Adw.ActionRow(title="whisper.cpp model file",
                            subtitle=escape(s["whisper_cpp_model"] or "Not set (ggml-*.bin)"))
        cpp_btn = Gtk.Button(icon_name="document-open-symbolic", valign=Gtk.Align.CENTER, css_classes=["flat"])

        def pick_model(*_):
            fd = Gtk.FileDialog(title="Choose a whisper.cpp model")

            def chosen(d, res):
                try:
                    f = d.open_finish(res)
                except GLib.Error:
                    return
                if f and f.get_path():
                    s["whisper_cpp_model"] = f.get_path()
                    cpp.set_subtitle(escape(f.get_path()))

            fd.open(self, None, chosen)

        cpp_btn.connect("clicked", pick_model)
        cpp.add_suffix(cpp_btn)
        cpp.set_activatable_widget(cpp_btn)
        stt.add(cpp)
        dlg.present(self)


class Application(Adw.Application):
    def __init__(self):
        flags = Gio.ApplicationFlags.HANDLES_OPEN
        if os.environ.get("PODSNIP_HOME"):
            # A separate library (tests, experiments) runs as its own instance instead of
            # handing off to an already-open Podsnip.
            flags |= Gio.ApplicationFlags.NON_UNIQUE
        super().__init__(application_id=APP_ID, flags=flags)
        self.lib: Library | None = None
        self.settings: Settings | None = None

    def do_startup(self):
        Adw.Application.do_startup(self)
        GLib.set_application_name(APP_NAME)
        icons = Gtk.IconTheme.get_for_display(Gdk.Display.get_default())
        bundled = Path(__file__).resolve().parent.parent / "packaging"
        if bundled.is_dir():
            icons.add_search_path(str(bundled))        # app icon works without install.sh
        Gtk.Window.set_default_icon_name(APP_ID if icons.has_icon(APP_ID) else "edit-cut-symbolic")
        ensure_dirs()
        self.settings = Settings()
        self.lib = Library(DB_PATH)
        css = Gtk.CssProvider()
        css.load_from_path(str(Path(__file__).with_name("style.css")))
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        quit_action = Gio.SimpleAction.new("quit", None)
        quit_action.connect("activate", lambda *_: self._quit())
        self.add_action(quit_action)
        for action, accels in {"app.quit": ["<Control>q"], "window.close": ["<Control>w"],
                               "win.open-file": ["<Control>o"], "win.import-files": ["<Control>i"],
                               "win.add-feed": ["<Control>n"], "win.preferences": ["<Control>comma"],
                               "win.shortcuts": ["<Control>question"]}.items():
            self.set_accels_for_action(action, accels)

    def _quit(self):
        for win in self.get_windows():
            win.close()
        self.quit()

    def _window(self) -> Window:
        win = self.props.active_window
        if win is None:
            win = Window(self)
        win.present()
        return win

    def do_activate(self):
        self._window()

    def do_open(self, files, n_files, hint):
        win = self._window()
        paths = [f.get_path() for f in files if f.get_path()]
        if paths:
            win.import_paths(paths, None, open_first=True)

    def do_shutdown(self):
        if self.lib:
            self.lib.close()
        Adw.Application.do_shutdown(self)


def main(argv=None) -> int:
    app = Application()
    return app.run(argv if argv is not None else sys.argv)
