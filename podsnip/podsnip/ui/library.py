"""Library page: shows in a sidebar, episodes and transcript quote search on the right."""

from __future__ import annotations

import os
import re

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk, Pango  # noqa: E402

from .. import archives, missing  # noqa: E402
from ..feeds import MIN_TRUSTED_SIZE  # noqa: E402
from ..util import format_duration, format_time, human_size  # noqa: E402
from .common import escape, icon_button, open_path, run_async  # noqa: E402
from .finder import open_web  # noqa: E402

ALL = -1
DOWNLOADED = -2
QUOTE_PAGE = 50          # quotes fetched per page while scrolling
LOAD_AHEAD_PX = 900      # start fetching the next page this far before the end of the list
EPISODE_PREVIEW = 5      # matching episodes shown above the quotes until "Show all"
REBUILD_MAX = 400        # quotes reloaded at once when the results changed under a deep scroll
EPISODE_PAGE = 80        # episode rows built at a time; more are added as you scroll
ROW_FIELDS = ("title", "show_title", "pub_date", "duration", "has_video", "file_path", "media_url",
              "has_transcript", "clip_count", "media_size", "removed_at", "archive_source", "note", "known_title")
MISSING_TIP = ("No episode with this number is in the podcast's feed. The publisher may have deleted it, "
               "or skipped the number. Search Archives looks for a copy elsewhere.")
SKIPPED_TIP = ("A copy of the feed from that time lists the episodes before and after this one, but not this number, "
               "so the podcast probably never used it.")


class LibraryPage(Gtk.Box):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.lib = win.lib
        self.show_id = ALL
        self.downloaded_only = False
        self.filter_mode = "all"                 # all | downloaded | missing
        self.episode_rows: dict[int, dict] = {}
        self._show_records: dict[int, dict] = {}
        self._row_ids: list[int] = []
        self._count_labels: dict[int, Gtk.Label] = {}
        self._downloading_ids: set[int] = set()
        self._quote_list: Gtk.ListBox | None = None
        self._episode_list: Gtk.ListBox | None = None
        self._episodes: list[dict] = []          # episodes in this view, in order; rows are built lazily
        self._episode_pos: dict[int, int] = {}
        self._episodes_built = 0
        self._episode_view: tuple = ()
        self._quote_query: tuple = ("", {})
        self._quote_ids: set[int] = set()
        self._quote_total = 0
        self._quote_count = 0
        self._quotes_loaded = 0
        self._quote_gen = 0
        self._loading_more = False
        self._more_check_queued = False
        self._show_all_episodes = False
        self._untranscribed: list[int] = []
        self._scroll_tick = 0
        self._search_timer = 0

        paned = Gtk.Paned(wide_handle=True, shrink_start_child=False, resize_start_child=False, hexpand=True)
        self.append(paned)

        # ------------------------------------------------ sidebar
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        side.set_size_request(240, -1)
        scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)
        self.shows_list = Gtk.ListBox(css_classes=["navigation-sidebar"])
        self.shows_list.connect("row-selected", self._on_show_selected)
        scroller.set_child(self.shows_list)
        side.append(scroller)
        add_box = Gtk.Box(spacing=6, margin_start=8, margin_end=8, margin_top=6, margin_bottom=8, homogeneous=True)
        add_feed = Gtk.Button(action_name="win.add-feed", tooltip_text="Subscribe to a podcast by its RSS feed URL")
        add_feed.set_child(Adw.ButtonContent(icon_name="network-wireless-symbolic", label="Add Feed"))
        add_box.append(add_feed)
        imp = Gtk.Button(action_name="win.import-files", tooltip_text="Add audio or video files to the library")
        imp.set_child(Adw.ButtonContent(icon_name="document-open-symbolic", label="Import"))
        add_box.append(imp)
        side.append(add_box)
        paned.set_start_child(side)

        # ------------------------------------------------ main area
        main = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin_top=12, margin_start=16,
                       margin_end=16)
        header = Gtk.Box(spacing=12)
        self.cover = Gtk.Image(pixel_size=72, css_classes=["show-cover"], overflow=Gtk.Overflow.HIDDEN,
                               visible=False, valign=Gtk.Align.CENTER)
        header.append(self.cover)
        titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True, valign=Gtk.Align.CENTER)
        self.show_title = Gtk.Label(xalign=0, css_classes=["title-2"], ellipsize=Pango.EllipsizeMode.END)
        self.show_meta = Gtk.Label(xalign=0, css_classes=["dim-label"], ellipsize=Pango.EllipsizeMode.END,
                                   lines=2, wrap=True)
        titles.append(self.show_title)
        titles.append(self.show_meta)
        self.batch_status = Gtk.Label(xalign=0, css_classes=["accent"], ellipsize=Pango.EllipsizeMode.END,
                                      visible=False)
        titles.append(self.batch_status)
        self.dl_status = Gtk.Label(xalign=0, css_classes=["accent"], ellipsize=Pango.EllipsizeMode.END,
                                   visible=False)
        titles.append(self.dl_status)
        self.find_status = Gtk.Label(xalign=0, css_classes=["accent"], ellipsize=Pango.EllipsizeMode.END,
                                     visible=False)
        titles.append(self.find_status)
        header.append(titles)
        self.transcribe_all_btn = Gtk.Button(css_classes=["suggested-action"], valign=Gtk.Align.CENTER)
        self.transcribe_all_btn.set_child(Adw.ButtonContent(icon_name="format-justify-left-symbolic",
                                                            label="Transcribe All"))
        self.transcribe_all_btn.connect("clicked", lambda *_: self._transcribe_all())
        header.append(self.transcribe_all_btn)
        self.stop_batch_btn = Gtk.Button(valign=Gtk.Align.CENTER, css_classes=["destructive-action"],
                                         tooltip_text="Stop transcribing. Finished transcripts are kept.")
        self.stop_batch_btn.set_child(Adw.ButtonContent(icon_name="media-playback-stop-symbolic", label="Stop"))
        self.stop_batch_btn.connect("clicked", lambda *_: self.win.transcriber.stop())
        header.append(self.stop_batch_btn)
        self.folder_btn = icon_button("folder-open-symbolic", "Open the folder downloads are saved in",
                                      self._open_downloads_folder)
        header.append(self.folder_btn)
        self.download_all_btn = Gtk.Button(valign=Gtk.Align.CENTER)
        self.download_all_btn.set_child(Adw.ButtonContent(icon_name="folder-download-symbolic",
                                                          label="Download All"))
        self.download_all_btn.connect("clicked", lambda *_: self._download_all())
        header.append(self.download_all_btn)
        self.stop_downloads_btn = Gtk.Button(valign=Gtk.Align.CENTER, css_classes=["destructive-action"],
                                             tooltip_text="Cancel this show's remaining downloads. "
                                                          "Episodes already downloaded are kept.")
        self.stop_downloads_btn.set_child(Adw.ButtonContent(icon_name="media-playback-stop-symbolic",
                                                            label="Stop Downloads"))
        self.stop_downloads_btn.connect("clicked", lambda *_: self._stop_show_downloads())
        header.append(self.stop_downloads_btn)
        self.refresh_btn = icon_button("view-refresh-symbolic", "Check the feed for new episodes",
                                       self._refresh_show)
        header.append(self.refresh_btn)
        self.delete_show_btn = icon_button("user-trash-symbolic", "Remove this show from the library",
                                           self._delete_show)
        header.append(self.delete_show_btn)
        main.append(header)

        search_row = Gtk.Box(spacing=8)
        self.search = Gtk.SearchEntry(placeholder_text="Search episodes, or find a quote across all transcripts…",
                                      hexpand=True)
        self.search.connect("search-changed", self._on_search_changed)
        search_row.append(self.search)
        self.filter_box = Gtk.Box(css_classes=["linked"])
        self.filter_all = Gtk.ToggleButton(label="All", active=True, tooltip_text="Show every episode")
        self.filter_dl = Gtk.ToggleButton(label="Downloaded", group=self.filter_all,
                                          tooltip_text="Only episodes saved on this computer, ready to clip")
        self.filter_missing = Gtk.ToggleButton(
            label="Missing", group=self.filter_all,
            tooltip_text="Episodes missing from the podcast: numbers it skipped, episodes the publisher "
                         "deleted from the feed, and downloads whose file is gone")
        for button in (self.filter_all, self.filter_dl, self.filter_missing):
            button.connect("toggled", self._on_filter_toggled)
            self.filter_box.append(button)
        search_row.append(self.filter_box)
        self.find_btn = Gtk.Button(visible=False)
        self.find_btn.connect("clicked", lambda *_: self._search_archives())
        search_row.append(self.find_btn)
        main.append(search_row)

        self.stack = Gtk.Stack(vexpand=True)
        self.list_scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)
        vadj = self.list_scroller.get_vadjustment()
        vadj.connect("value-changed", self._maybe_load_more)
        vadj.connect("changed", self._maybe_load_more)
        self.results = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_bottom=16)
        self.list_scroller.set_child(self.results)
        self.stack.add_named(self.list_scroller, "list")
        empty = Adw.StatusPage(icon_name="audio-x-generic-symbolic", title="Your Library Is Empty",
                               description="Subscribe to a podcast feed, import episodes you already have, or "
                                           "just open any audio or video file to start clipping.")
        btns = Gtk.Box(spacing=12, halign=Gtk.Align.CENTER)
        for label, action, css in (("Add Podcast Feed…", "win.add-feed", "suggested-action"),
                                   ("Import Files…", "win.import-files", None),
                                   ("Open a File…", "win.open-file", None)):
            b = Gtk.Button(label=label, action_name=action, css_classes=["pill"] + ([css] if css else []))
            btns.append(b)
        empty.set_child(btns)
        self.stack.add_named(empty, "empty")
        self.stack.add_named(Adw.StatusPage(icon_name="edit-find-symbolic", title="No Results",
                                            description="Nothing matched your search."), "none")
        self.stack.add_named(Adw.StatusPage(icon_name="emblem-ok-symbolic", title="Nothing Missing",
                                            description="No gaps in the episode numbering, no episodes deleted "
                                                        "from the feed, and every download is still on disk. "
                                                        "Search Archives can still check old copies of the feed "
                                                        "for episodes that were deleted before you subscribed."),
                             "no-missing")
        self.stack.add_named(Adw.StatusPage(icon_name="folder-download-symbolic", title="No Downloads Yet",
                                            description="Episodes you download or import show up here, "
                                                        "newest first, ready to clip."), "no-downloads")
        main.append(self.stack)
        paned.set_end_child(main)
        paned.set_position(250)

        self.win.download_listeners.append(self._on_download_progress)
        self.win.transcriber.listeners.append(self._on_transcriber_update)
        self.win.finder.listeners.append(self._update_finder)
        self.refresh()

    # ------------------------------------------------------------------ public
    def refresh(self, select: int | None = None):
        """Rebuild the sidebar and the episode list. Stays scrolled where it was unless the view changes."""
        same_view = select is None or select == self.show_id
        if select is not None:
            self.show_id = select
        self._rebuild_sidebar()
        self._render(keep_scroll=same_view)

    def episode_changed(self, episode_id: int):
        """One episode changed (e.g. finished downloading): update it without moving the list."""
        self._update_sidebar_counts()
        self._render_header()
        ep = self.lib.get_episode(episode_id)
        in_view = ep is not None and self._matches_view(ep)
        pos = self._episode_pos.get(episode_id, -1)
        if episode_id in self.episode_rows and in_view and episode_id not in self._downloading_ids:
            self._replace_row(episode_id, ep)
            if 0 <= pos < self._episodes_built:
                self._episodes[pos] = ep
        elif in_view and pos >= self._episodes_built:
            self._episodes[pos] = ep                    # row not built yet: it will show the new state
        elif in_view or episode_id in self.episode_rows:
            self._populate(keep_scroll=True)     # the episode joins or leaves this view

    # ------------------------------------------------------------------ sidebar
    def _sidebar_counts(self, shows: list[dict], stats: dict) -> dict[int, int]:
        counts = {ALL: stats["episodes"], DOWNLOADED: stats["downloaded"]}
        counts.update({s["id"]: s["episode_count"] for s in shows})
        return counts

    def _update_sidebar_counts(self):
        """Refresh the numbers in the sidebar without rebuilding it (keeps its scroll and selection)."""
        shows = self.lib.list_shows()
        if [s["id"] for s in shows] != self._row_ids[2:]:
            self._rebuild_sidebar()
            return
        self._show_records = {s["id"]: s for s in shows}
        for sid, n in self._sidebar_counts(shows, self.lib.stats()).items():
            if sid in self._count_labels:
                self._count_labels[sid].set_text(str(n))

    def _rebuild_sidebar(self):
        shows = self.lib.list_shows()
        if self.show_id not in (ALL, DOWNLOADED) and not any(s["id"] == self.show_id for s in shows):
            self.show_id = ALL
        counts = self._sidebar_counts(shows, self.lib.stats())
        self.shows_list.remove_all()
        rows = [(ALL, "All Episodes", "view-list-symbolic"),
                (DOWNLOADED, "Downloaded", "folder-download-symbolic")]
        rows += [(s["id"], s["title"], "network-wireless-symbolic" if s["feed_url"] else "folder-symbolic")
                 for s in shows]
        self._show_records = {s["id"]: s for s in shows}
        self._row_ids = [r[0] for r in rows]
        self._count_labels = {}
        target = None
        for sid, title, icon in rows:
            row = Gtk.ListBoxRow()
            box = Gtk.Box(spacing=10, margin_top=4, margin_bottom=4)
            box.append(Gtk.Image(icon_name=icon))
            box.append(Gtk.Label(label=title, xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END))
            self._count_labels[sid] = Gtk.Label(label=str(counts[sid]), css_classes=["dim-label", "caption"])
            box.append(self._count_labels[sid])
            row.set_child(box)
            if sid == DOWNLOADED:
                row.set_tooltip_text("Everything saved on this computer, most recently downloaded first")
            self.shows_list.append(row)
            if sid == self.show_id:
                target = row
        self._selecting = True
        self.shows_list.select_row(target)
        self._selecting = False

    def _on_show_selected(self, _lb, row):
        if row is None or getattr(self, "_selecting", False):
            return
        if self._row_ids[row.get_index()] == self.show_id:
            return                                      # already showing it; don't reset the list
        self.show_id = self._row_ids[row.get_index()]
        self._show_all_episodes = False
        self._render(keep_scroll=False)

    def _current_show(self) -> dict | None:
        return self._show_records.get(self.show_id)

    # ------------------------------------------------------------------ header
    def _render(self, keep_scroll: bool = False):
        self._render_header()
        self._populate(keep_scroll=keep_scroll)

    def _render_header(self):
        show = self._current_show()
        self.folder_btn.set_visible(self.show_id == DOWNLOADED)
        if show:
            self.show_title.set_text(show["title"])
            meta = [show.get("author") or "", f"{show['episode_count']} episodes",
                    f"{show['local_count']} downloaded" if show["feed_url"] else "local files"]
            if show["feed_url"]:
                eps = self.lib.list_episodes(show["id"])          # once: big shows have thousands
                todo, total, _est = self.win.download_all_plan(show["id"], episodes=eps)
                self._download_all_count, self._download_all_size = len(todo), total
                left, left_size, _est = self.win.download_all_plan(show["id"], include_queued=True, episodes=eps)
                if left:
                    meta.append(f"about {human_size(left_size)} to download the other {len(left)}"
                                if show["local_count"] else f"about {human_size(left_size)} to download them all")
                n_missing = self._missing_count(eps)
                if n_missing:
                    meta.append(f"{n_missing} missing")
                self.filter_missing.set_label(f"Missing ({n_missing:,})" if n_missing else "Missing")
            desc = (show.get("description") or "").replace("\n", " ")
            self.show_meta.set_text("  ·  ".join(m for m in meta if m) + (f"\n{desc}" if desc else ""))
            self.refresh_btn.set_visible(bool(show["feed_url"]))
            self.delete_show_btn.set_visible(True)
            self.filter_box.set_visible(bool(show["feed_url"]))      # local shows are all on disk anyway
            self._update_download_controls()
            sid = show["id"]
            self.win.load_show_image(show.get("image_url") or "",
                                     lambda tex: self._set_cover(tex) if self.show_id == sid else None)
            self._update_batch_controls()
            self._update_finder()
            return
        self.refresh_btn.set_visible(False)
        self.delete_show_btn.set_visible(False)
        self.cover.set_visible(False)
        self.filter_missing.set_label("Missing")
        self._update_download_controls()
        stats = self.lib.stats()
        if self.show_id == DOWNLOADED:
            self.filter_box.set_visible(False)
            size = 0
            self._untranscribed = []
            transcribed = 0
            for ep in self.lib.list_episodes(downloaded=True, recent_downloads_first=True):
                try:
                    size += os.path.getsize(ep["file_path"])
                except OSError:
                    continue                                   # file missing: can't transcribe it either
                if ep["has_transcript"]:
                    transcribed += 1
                else:
                    self._untranscribed.append(ep["id"])
            n = stats["downloaded"]
            self.show_title.set_text("Downloaded")
            self.show_meta.set_text(f"{n} episode{'s' if n != 1 else ''}  ·  {transcribed} with transcripts  ·  "
                                    f"{human_size(size)} on disk  ·  most recent first")
        else:
            self.filter_box.set_visible(True)
            self.show_title.set_text("All Episodes")
            self.show_meta.set_text(f"{stats['shows']} shows  ·  {stats['episodes']} episodes  ·  "
                                    f"{stats['downloaded']} downloaded  ·  {stats['clips']} clips")
        self._update_batch_controls()
        self._update_finder()

    def _with_notes(self, gaps: list[dict]) -> list[dict]:
        """Add what an archive search learned about these missing numbers."""
        return missing.apply_notes(gaps, self.lib.gap_notes()) if gaps else gaps

    def _missing_count(self, episodes: list[dict]) -> int:
        """How many of one show's episodes are missing."""
        gaps = self._with_notes(missing.find_gaps(episodes))
        return missing.count_missing(missing.missing_list(episodes, gaps))

    def _update_finder(self):
        """The Search Archives button, shown with the Missing filter, and the search's progress."""
        finder = self.win.finder
        on = self._filters()["missing"]
        self.find_btn.set_visible(on)
        self.find_btn.set_sensitive(finder.status != "Stopping…" or not finder.running)
        self.find_btn.set_child(Adw.ButtonContent(
            icon_name="media-playback-stop-symbolic" if finder.running else "edit-find-symbolic",
            label="Stop Search" if finder.running else "Search Archives"))
        self.find_btn.set_css_classes(["destructive-action"] if finder.running else ["suggested-action"])
        self.find_btn.set_tooltip_text(
            "Stop looking" if finder.running else
            "Look for missing and deleted episodes in the Internet Archive and in old copies of the podcast's "
            "feed. This can take several minutes; you can keep using Podsnip meanwhile.")
        self.find_status.set_visible(on and finder.running)
        self.find_status.set_text(f"{finder.status}  ({int(finder.fraction * 100)}%)")

    def _search_archives(self):
        finder = self.win.finder
        if finder.running:
            finder.stop()
        elif self.show_id != ALL:
            finder.start([self.show_id])
        else:                                           # every show that has something missing
            finder.start([sid for sid, show in self._show_records.items()
                          if show["feed_url"] and self._missing_count(self.lib.list_episodes(sid))])

    def _update_batch_controls(self):
        q = self.win.transcriber
        in_view = self.show_id == DOWNLOADED
        self.stop_batch_btn.set_visible(in_view and q.running)
        self.stop_batch_btn.set_sensitive(not q.stopped)
        pending = [i for i in self._untranscribed if q.state(i) is None]
        self.transcribe_all_btn.set_visible(in_view and not q.running)
        self.transcribe_all_btn.set_sensitive(bool(pending))
        self.transcribe_all_btn.get_child().set_label(f"Transcribe All ({len(pending)})" if pending
                                                      else "Transcribe All")
        self.transcribe_all_btn.set_tooltip_text(
            f"Make transcripts for the {len(pending)} downloaded episode{'s' if len(pending) != 1 else ''} that "
            "don't have one yet, one after another. You can keep using Podsnip meanwhile." if pending
            else "Every downloaded episode already has a transcript.")
        if in_view and q.running:
            if q.stopped:
                text = "Stopping…"
            else:
                n, total = q.position()
                text = f"Transcribing {n} of {total}"
                if q.current is not None:
                    text += f":  {q.current_title}"
                    if q.fraction is not None:
                        text += f"  ({int(q.fraction * 100)}%)"
            self.batch_status.set_text(text)
        self.batch_status.set_visible(in_view and q.running)

    def _transcribe_all(self):
        q = self.win.transcriber
        if q.engine_ready():
            q.start([i for i in self._untranscribed if q.state(i) is None])

    def _on_transcriber_update(self, episode_id):
        if episode_id is None:
            for eid in self.episode_rows:
                self._apply_transcribe_state(eid)
        else:
            self._apply_transcribe_state(episode_id)
        self._update_batch_controls()

    def _apply_transcribe_state(self, episode_id):
        widgets = self.episode_rows.get(episode_id)
        if not widgets or "tprogress" not in widgets:   # none, or a missing-episode placeholder
            return
        q = self.win.transcriber
        state = q.state(episode_id)
        bar = widgets["tprogress"]
        bar.set_visible(state is not None)
        if state == "queued":
            bar.set_fraction(0)
            bar.set_text("Waiting to transcribe")
        elif state == "running":
            f = q.fraction
            bar.set_fraction(f or 0)
            bar.set_text("Stopping…" if q.stopped else "Getting ready…" if f is None
                         else f"Transcribing {int(f * 100)}%")

    def _set_cover(self, texture):
        self.cover.set_from_paintable(texture)
        self.cover.set_visible(texture is not None)

    def _open_downloads_folder(self):
        folder = self.win.settings.media_dir
        folder.mkdir(parents=True, exist_ok=True)
        open_path(self.win, str(folder))

    # ------------------------------------------------------------------ episode list
    def _on_search_changed(self, _entry):
        self._show_all_episodes = False
        if self._search_timer:
            GLib.source_remove(self._search_timer)
        self._search_timer = GLib.timeout_add(200, self._search_fire)

    def _search_fire(self):
        self._search_timer = 0
        self._populate()
        return False

    def _on_filter_toggled(self, button):
        if not button.get_active():
            return                                      # the button being switched off; its partner handles it
        self.filter_mode = ("downloaded" if button is self.filter_dl
                            else "missing" if button is self.filter_missing else "all")
        self.downloaded_only = self.filter_mode == "downloaded"
        self._update_finder()
        self._populate()

    def _filters(self) -> dict:
        """Query arguments for the current view."""
        if self.show_id == DOWNLOADED:
            return {"show_id": None, "downloaded": True, "recent_downloads_first": True, "missing": False}
        show_filter = None if self.show_id == ALL else self.show_id
        local_show = show_filter is not None and not (self._current_show() or {}).get("feed_url")
        downloaded = True if self.filter_mode == "downloaded" and not local_show else None
        return {"show_id": show_filter, "downloaded": downloaded,
                "missing": self.filter_mode == "missing" and not local_show}

    def _matches_view(self, ep: dict) -> bool:
        f = self._filters()
        if f["show_id"] is not None and ep["show_id"] != f["show_id"]:
            return False
        if f["downloaded"] and not ep["file_path"]:
            return False
        if f["missing"] and not missing.is_gone(ep):
            return False
        text = self.search.get_text().strip().lower()
        if text and not any(text in (ep.get(k) or "").lower()
                            for k in ("title", "description", "show_title", "notes")):
            return False
        return True

    def _populate(self, keep_scroll: bool = False):
        adj = self.list_scroller.get_vadjustment()
        saved = adj.get_value() if keep_scroll else 0.0
        text = self.search.get_text().strip()
        f = self._filters()
        qf = {"show_id": f["show_id"], "downloaded": f["downloaded"]}
        count = self.lib.count_segments(text, **qf) if text and not f["missing"] else 0
        # Same search, same results: keep the quote rows already built (could be thousands).
        reuse = (keep_scroll and self._quote_list is not None and self._quote_query == (text, qf)
                 and count == self._quote_count)
        episodes = self.lib.list_episodes(f["show_id"], text or None, limit=None,
                                          downloaded=f["downloaded"],
                                          recent_downloads_first=f.get("recent_downloads_first", False))
        if f["missing"]:
            # Gaps are worked out from a show's whole numbering, so look at every episode for them.
            gaps = self._with_notes(missing.gaps_by_show(self.lib.list_episodes(f["show_id"]) if text else episodes))
            if text:
                gaps = [g for g in gaps
                        if text.lower() in f"{g['title']} {g['known_title']} {g['show_title']}".lower()]
            episodes = missing.missing_list(episodes, gaps)
        elif f["show_id"] is not None and not text and not f["downloaded"]:
            episodes = missing.interleave(episodes, self._with_notes(missing.find_gaps(episodes)))
        downloading = []
        if self.show_id == DOWNLOADED and not text:
            downloading = [ep for ep in (self.lib.get_episode(i) for i in self.win.downloads) if ep]
        self._downloading_ids = {ep["id"] for ep in downloading}
        # Quotes load a page at a time as you scroll (see _load_more_quotes).
        quotes = []
        if not reuse:
            self._quote_gen += 1
            self._loading_more = False
            self._quote_list = None
            self._quote_query = (text, qf)
            self._quote_count = self._quote_total = count
            first = max(QUOTE_PAGE, min(self._quotes_loaded, REBUILD_MAX) if keep_scroll else 0)
            quotes = self.lib.search_segments(text, limit=first, **qf) if count else []
            self._quote_ids = {q["id"] for q in quotes}
            self._quotes_loaded = len(quotes)
        has_quotes = reuse or bool(quotes)
        # When there are quotes too, show a few matching episodes and keep the endless quote
        # list last, so everything stays reachable by scrolling.
        preview = has_quotes and not self._show_all_episodes
        shown = episodes[:EPISODE_PREVIEW] if preview else episodes
        view = (self.show_id, text, f["show_id"], f["downloaded"], f["missing"], preview)
        built_before = self._episodes_built
        # Same view: update the episode rows already built instead of rebuilding them all.
        keep_list = (keep_scroll and bool(shown) and not preview and self._episode_list is not None
                     and self._episode_view == view
                     and self._sync_episode_list(shown, max(EPISODE_PAGE, built_before)))
        keep = [w for w in (self._episode_list if keep_list else None,
                            self._quote_list if reuse else None,
                            self.quote_footer if reuse else None) if w is not None]
        child = self.results.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            if not any(child is w for w in keep):
                self.results.remove(child)
            child = nxt
        if not keep_list:
            self.episode_rows.clear()
            self._episode_list, self._episodes, self._episode_pos, self._episodes_built = None, [], {}, 0
        self._episode_view = view
        if not episodes and not has_quotes and not downloading:
            stats = self.lib.stats()
            if text:
                self.stack.set_visible_child_name("none")
            elif f["missing"]:
                self.stack.set_visible_child_name("no-missing")
            elif self.show_id == DOWNLOADED or f["downloaded"]:
                self.stack.set_visible_child_name("no-downloads")
            else:
                self.stack.set_visible_child_name("list" if stats["episodes"] else "empty")
            return
        self.stack.set_visible_child_name("list")
        parts: list[Gtk.Widget] = []
        if downloading:
            parts.append(_section_label(f"Downloading ({len(downloading)})"))
            dlist = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])
            for ep in downloading:
                dlist.append(self._episode_row(ep))
            parts.append(dlist)
            waiting = self.win.dl.counts()[1]
            if waiting:
                parts.append(Gtk.Label(label=f"…and {waiting:,} more waiting their turn",
                                       css_classes=["dim-label", "caption"], xalign=0))
        if episodes:
            if has_quotes or text or downloading:
                label = "Downloaded" if self.show_id == DOWNLOADED else "Episodes"
                parts.append(_section_label(f"{label} ({len(episodes):,})"))
            if not keep_list:
                # Rows are built a page at a time as you scroll (see _load_more): building thousands
                # of rows at once froze the window for many seconds.
                self._episode_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE,
                                                 css_classes=["boxed-list"])
                self._episodes = shown
                self._episode_pos = {ep["id"]: i for i, ep in enumerate(shown)}
                self._append_episodes(max(EPISODE_PAGE, built_before if keep_scroll else 0))
                if len(shown) < len(episodes):
                    more = Gtk.Button(label=f"Show all {len(episodes):,} matching episodes",
                                      css_classes=["flat"], margin_top=4, margin_bottom=4)
                    more.connect("clicked", self._on_show_all_episodes)
                    self._episode_list.append(Gtk.ListBoxRow(child=more, activatable=False))
            parts.append(self._episode_list)
        if has_quotes:
            parts.append(_section_label(f"Quotes in transcripts ({self._quote_count:,})"))
            if not reuse:
                self._quote_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])
                for q in quotes:
                    self._quote_list.append(self._quote_row(q))
                self.quote_footer = Gtk.Label(css_classes=["dim-label", "caption"], margin_top=4)
            parts += [self._quote_list, self.quote_footer]
            self._update_quote_footer()
        prev = None
        for w in parts:                     # kept lists stay put (moving thousands of rows is slow)
            if w.get_parent() is None:
                self.results.insert_child_after(w, prev)
            else:
                self.results.reorder_child_after(w, prev)
            prev = w
        self._hold_scroll(saved)
        self._maybe_load_more()

    # ------------------------------------------------------------------ endless quote list
    def _on_show_all_episodes(self, _button):
        self._show_all_episodes = True
        self._populate(keep_scroll=True)

    def _update_quote_footer(self):
        loaded, total = self._quotes_loaded, self._quote_total
        if loaded < total:
            self.quote_footer.set_text(f"Showing {loaded:,} of {total:,} quotes · scroll down for more")
        else:
            self.quote_footer.set_text(f"End of results · {total:,} quote{'s' if total != 1 else ''}")

    def _maybe_load_more(self, *_):
        """Called on scroll/resize: add more rows once the end of a list comes near."""
        if not self._more_check_queued:
            self._more_check_queued = True
            GLib.idle_add(self._load_more)              # not during layout: adding rows resizes the list

    def _load_more(self):
        self._more_check_queued = False
        if self.stack.get_visible_child_name() != "list":
            return False
        if self._episode_list is not None and self._episodes_built < len(self._episodes):
            ok, bounds = self._episode_list.compute_bounds(self.results)
            adj = self.list_scroller.get_vadjustment()
            if ok and adj.get_value() + adj.get_page_size() >= bounds.get_y() + bounds.get_height() - LOAD_AHEAD_PX:
                self._append_episodes(EPISODE_PAGE)    # the list grows, which checks again
        self._load_more_quotes()
        return False

    @staticmethod
    def _row_key(ep: dict) -> tuple:
        """What an episode row shows: if this is unchanged, the row can stay."""
        local = bool(ep["file_path"]) and os.path.exists(ep["file_path"])
        return (local,) + tuple(ep.get(k) for k in ROW_FIELDS)

    def _sync_episode_list(self, shown: list[dict], target: int) -> bool:
        """Bring the built episode rows up to date with `shown`: keep unchanged rows, add new ones,
        drop removed ones. Returns False (changing nothing) if episodes changed order."""
        old = self._episodes[:self._episodes_built]
        new = shown[:target]
        old_by_id = {ep["id"]: ep for ep in old}
        keep = {ep["id"] for ep in new if ep["id"] in old_by_id and ep["id"] in self.episode_rows
                and self._row_key(old_by_id[ep["id"]]) == self._row_key(ep)}
        if [ep["id"] for ep in old if ep["id"] in keep] != [ep["id"] for ep in new if ep["id"] in keep]:
            return False
        rows = {}
        for ep in old:
            widgets = self.episode_rows.get(ep["id"])
            if ep["id"] in keep:
                rows[ep["id"]] = widgets
            elif widgets and widgets["row"].get_parent() is self._episode_list:
                self._episode_list.remove(widgets["row"])
        self.episode_rows.clear()
        self.episode_rows.update(rows)
        for i, ep in enumerate(new):
            if ep["id"] not in keep:
                self._episode_list.insert(self._gap_row(ep) if ep.get("missing") else self._episode_row(ep), i)
        self._episodes = shown
        self._episode_pos = {ep["id"]: i for i, ep in enumerate(shown)}
        self._episodes_built = len(new)
        return True

    def _append_episodes(self, n: int):
        start = self._episodes_built
        for ep in self._episodes[start:start + n]:
            self._episode_list.append(self._gap_row(ep) if ep.get("missing") else self._episode_row(ep))
        self._episodes_built = min(len(self._episodes), start + n)

    def _load_more_quotes(self):
        if (self._quote_list is None or self._loading_more or self._quotes_loaded >= self._quote_total
                or self.stack.get_visible_child_name() != "list"):
            return False
        adj = self.list_scroller.get_vadjustment()
        if adj.get_value() + adj.get_page_size() < adj.get_upper() - LOAD_AHEAD_PX:
            return False
        self._loading_more = True
        gen, (text, qf), offset = self._quote_gen, self._quote_query, self._quotes_loaded
        run_async(lambda: self.lib.search_segments(text, limit=QUOTE_PAGE, offset=offset, **qf),
                  on_done=lambda page: self._append_quotes(gen, page),
                  on_error=lambda _e: self._append_quotes(gen, []))
        return False

    def _append_quotes(self, gen, page):
        if gen != self._quote_gen:
            return                                      # the search changed meanwhile
        self._loading_more = False
        fresh = [q for q in page if q["id"] not in self._quote_ids]   # transcripts may change mid-scroll
        for q in fresh:
            self._quote_ids.add(q["id"])
            self._quote_list.append(self._quote_row(q))
        self._quotes_loaded += len(fresh)
        if len(page) < QUOTE_PAGE:
            self._quote_total = self._quotes_loaded     # reached the end
        self._update_quote_footer()
        self._maybe_load_more()                          # keep going if the window still isn't full

    def _hold_scroll(self, value: float):
        """Put the list back at `value` and keep it there while the rebuilt rows are laid out."""
        adj = self.list_scroller.get_vadjustment()
        adj.set_value(value)
        if self._scroll_tick:
            self.list_scroller.remove_tick_callback(self._scroll_tick)
        frames = {"n": 0}

        def tick(_widget, _clock):
            frames["n"] += 1
            target = min(value, max(adj.get_upper() - adj.get_page_size(), 0.0))
            if abs(adj.get_value() - target) > 0.5:
                adj.set_value(target)
            if frames["n"] < 8:
                return True
            self._scroll_tick = 0
            return False

        self._scroll_tick = self.list_scroller.add_tick_callback(tick)

    def _replace_row(self, episode_id: int, ep: dict):
        """Swap one episode's row for a freshly built one, in the same place."""
        old = self.episode_rows[episode_id]["row"]
        listbox = old.get_parent()
        if listbox is None:
            return
        focus = self.win.get_focus()
        had_focus = focus is not None and (focus is old or focus.is_ancestor(old))
        saved = self.list_scroller.get_vadjustment().get_value()
        new = self._episode_row(ep)
        listbox.insert(new, old.get_index())
        listbox.remove(old)
        if had_focus:
            self.episode_rows[episode_id]["button"].grab_focus()
        self._hold_scroll(saved)

    def _quote_row(self, q: dict) -> Gtk.Widget:
        parts = re.split("(\x02|\x03)", q["snippet"])
        snippet = "".join("<b>" if p == "\x02" else "</b>" if p == "\x03" else escape(p) for p in parts)
        row = Adw.ActionRow(title=f"“{snippet}”", subtitle=escape(
            f"{q['show_title']}  ·  {q['episode_title']}  ·  {format_time(q['start'], 0)}"), activatable=True)
        row.set_title_lines(3)
        row.add_prefix(Gtk.Image(icon_name="format-justify-left-symbolic"))
        btn = Gtk.Button(label="Clip This", valign=Gtk.Align.CENTER, css_classes=["flat"])
        row.add_suffix(btn)
        pad_a, pad_b = float(self.win.settings["pad_before"]), float(self.win.settings["pad_after"])

        def open_quote(*_):
            self.win.open_episode(q["episode_id"], rng=(max(0, q["start"] - pad_a), q["end"] + pad_b))

        row.connect("activated", open_quote)
        btn.connect("clicked", open_quote)
        return row

    def _episode_row(self, ep: dict) -> Gtk.Widget:
        local = bool(ep["file_path"]) and os.path.exists(ep["file_path"])
        bits = []
        if self.show_id in (ALL, DOWNLOADED):
            bits.append(ep["show_title"])
        if ep["pub_date"]:
            bits.append(ep["pub_date"][:10])
        if ep["duration"]:
            bits.append(format_duration(ep["duration"]))
        if ep["has_video"]:
            bits.append("video")
        if local and ep["media_url"] and self.show_id != DOWNLOADED:
            bits.append("downloaded")
        if ep["has_transcript"]:
            bits.append("transcript")
        if ep["clip_count"]:
            bits.append(f"{ep['clip_count']} clip{'s' if ep['clip_count'] != 1 else ''}")
        if ep.get("archive_source"):
            bits.append(f"recovered: {ep['archive_source']}")
        elif ep.get("removed_at"):
            bits.append("deleted from the feed")
        if ep["file_path"] and not local:
            bits.append("file missing")
        if local and ep["media_url"]:
            try:
                bits.append(human_size(os.path.getsize(ep["file_path"])))
            except OSError:
                pass
        elif not local and (ep.get("media_size") or 0) >= MIN_TRUSTED_SIZE:
            bits.append(human_size(ep["media_size"]))
        row = Adw.ActionRow(title=escape(ep["title"]), subtitle=escape("  ·  ".join(bits)), activatable=True)
        row.set_title_lines(2)
        icon = Gtk.Image(icon_name="video-x-generic-symbolic" if ep["has_video"] else "audio-x-generic-symbolic")
        icon.add_css_class("accent" if local else "dim-label")
        icon.set_tooltip_text("On this computer" if local else "Not downloaded")
        row.add_prefix(icon)
        tprogress = Gtk.ProgressBar(valign=Gtk.Align.CENTER, visible=False, show_text=True,
                                    tooltip_text="Transcribe All is working through the downloaded episodes")
        tprogress.set_size_request(170, -1)
        row.add_suffix(tprogress)
        progress = Gtk.ProgressBar(valign=Gtk.Align.CENTER, visible=False, show_text=True)
        progress.set_size_request(120, -1)
        row.add_suffix(progress)
        if ep.get("archive_source") and (local or not ep["file_path"]):
            row.add_suffix(_badge("Recovered", "success",
                                  "This episode isn't in the podcast's feed any more. Podsnip found this copy here: "
                                  f"{ep['archive_source']}."))
        elif ep.get("removed_at") and not ep.get("archive_source"):
            row.add_suffix(_badge("Deleted", "error",
                                  f"The publisher deleted this episode from the feed (noticed "
                                  f"{ep['removed_at'][:10]}). " + ("Your downloaded copy is kept." if local else
                                  "Its download link may no longer work.")))
        elif ep["file_path"] and not local:
            row.add_suffix(_badge("File missing", "warning",
                                  "This episode's downloaded file isn't on disk any more. "
                                  "Download it again, or remove it from the library."))
        if local:
            btn = Gtk.Button(valign=Gtk.Align.CENTER, css_classes=["suggested-action"], tooltip_text="Open in the clip editor")
            btn.set_child(Adw.ButtonContent(icon_name="edit-cut-symbolic", label="Clip"))
            btn.connect("clicked", lambda *_: self.win.open_episode(ep["id"]))
        elif ep["media_url"]:
            btn = Gtk.Button(valign=Gtk.Align.CENTER, tooltip_text="Download the episode so you can clip it")
            btn.set_child(Adw.ButtonContent(icon_name="folder-download-symbolic", label="Download"))
            btn.connect("clicked", lambda *_: self.win.download_episode(ep["id"]))
        else:
            btn = Gtk.Label(label="No media", css_classes=["dim-label"])
        row.add_suffix(btn)
        dl_cancel = Gtk.Button(icon_name="process-stop-symbolic", valign=Gtk.Align.CENTER, visible=False,
                               css_classes=["flat", "circular"], tooltip_text="Cancel this download")
        dl_cancel.connect("clicked", lambda *_: self.win.dl.cancel(ep["id"]))
        row.add_suffix(dl_cancel)
        # The menu is made when it's first opened: thousands of ready-made menus made the list very slow.
        menu_btn = Gtk.MenuButton(icon_name="view-more-symbolic", valign=Gtk.Align.CENTER, css_classes=["flat"],
                                  tooltip_text="More actions")
        menu_btn.set_create_popup_func(lambda b, eid=ep["id"]: self._fill_episode_menu(b, eid))
        row.add_suffix(menu_btn)
        row.connect("activated", lambda *_: self.win.open_episode(ep["id"]) if local
                    else self.win.download_episode(ep["id"]))
        self.episode_rows[ep["id"]] = {"row": row, "progress": progress, "button": btn, "tprogress": tprogress,
                                       "dl_cancel": dl_cancel, "menu": menu_btn}
        self._apply_download_state(ep["id"])
        self._apply_transcribe_state(ep["id"])
        return row

    def _gap_row(self, gap: dict) -> Gtk.Widget:
        """A placeholder for a number missing from the show's episode numbering."""
        older, newer = gap["older"], gap["newer"]
        bits = [gap["show_title"]] if self.show_id in (ALL, DOWNLOADED) else []
        bits.append(f"not in the feed  ·  between {gap['label']}{gap['older_number']} ({older['pub_date'][:10]}) "
                    f"and {gap['label']}{gap['newer_number']} ({newer['pub_date'][:10]})")
        if gap["note"] == "unfound":
            bits.append("not found in the archives")
        row = Adw.ActionRow(title=escape(gap["known_title"] or gap["title"]), subtitle=escape("  ·  ".join(bits)),
                            activatable=False,
                            tooltip_text=SKIPPED_TIP if gap["note"] == "skipped" else MISSING_TIP)
        row.add_prefix(Gtk.Image(icon_name="dialog-question-symbolic", css_classes=["dim-label"]))
        if gap["note"] == "skipped":
            row.add_suffix(_badge("Never published?", "dim-label", SKIPPED_TIP))
        else:
            row.add_suffix(_badge("Missing", "warning", MISSING_TIP))
            if self.filter_mode == "missing":
                title = gap["known_title"] or gap["title"]
                row.add_suffix(icon_button(
                    "web-browser-symbolic", "Search the web for this episode",
                    lambda *_: open_web(self.win, archives.web_search_url(gap["show_title"], title)), css="flat"))
        self.episode_rows[gap["id"]] = {"row": row}
        return row

    def _fill_episode_menu(self, button: Gtk.MenuButton, episode_id: int):
        ep = self.lib.get_episode(episode_id)
        if ep:
            local = bool(ep["file_path"]) and os.path.exists(ep["file_path"])
            button.set_menu_model(self._episode_menu(ep, local))

    def _episode_menu(self, ep: dict, local: bool) -> Gio.Menu:
        menu = Gio.Menu()
        target = GLib.Variant.new_int64(ep["id"])

        def add(section, label, action):
            item = Gio.MenuItem.new(label, None)
            item.set_action_and_target_value(action, target)
            section.append_item(item)

        main = Gio.Menu()
        if local:
            add(main, "Open in Editor", "win.episode-open")
            add(main, "Show File in Folder", "win.episode-reveal")
        elif ep["media_url"]:
            add(main, "Download", "win.episode-download")
        add(main, "Details…", "win.episode-details")
        menu.append_section(None, main)
        tr = Gio.Menu()
        if ep.get("transcript_url"):
            add(tr, "Fetch Transcript from Feed", "win.episode-fetch-transcript")
        if local:
            add(tr, "Import Transcript File…", "win.episode-import-transcript")
        menu.append_section(None, tr)
        danger = Gio.Menu()
        add(danger, "Remove from Library…", "win.episode-delete")
        menu.append_section(None, danger)
        return menu

    def _on_download_progress(self, episode_id, fraction):
        if episode_id is not None:
            self._apply_download_state(episode_id)
        if episode_id is None or fraction is None or fraction < 0 or fraction == 0:
            self._update_download_controls()            # something started, stopped or was queued

    def _apply_download_state(self, episode_id):
        widgets = self.episode_rows.get(episode_id)
        if not widgets or "progress" not in widgets:     # none, or a missing-episode placeholder
            return
        dl = self.win.dl
        bar, btn, cancel = widgets["progress"], widgets["button"], widgets["dl_cancel"]
        state = dl.state(episode_id)
        bar.set_visible(state is not None)
        btn.set_visible(state is None)
        cancel.set_visible(state is not None)
        if state == "waiting":
            bar.set_fraction(0)
            bar.set_text("Waiting")
        elif state == "active":
            fraction = dl.active[episode_id]["fraction"]
            if fraction is None:
                bar.pulse()
                bar.set_text("Downloading…")
            else:
                bar.set_fraction(fraction)
                bar.set_text(f"{int(fraction * 100)}%")

    def _update_download_controls(self):
        show = self._current_show()
        feed = bool(show and show["feed_url"])
        active, waiting = self.win.dl.counts(show["id"]) if feed else (0, 0)
        busy = feed and (active or waiting)
        self.stop_downloads_btn.set_visible(bool(busy))
        self.download_all_btn.set_visible(feed and not busy)
        self.dl_status.set_visible(bool(busy))
        if busy:
            self.dl_status.set_text(f"Downloading {active}" + (f"  ·  {waiting:,} waiting" if waiting else ""))
        if feed and not busy:
            n = getattr(self, "_download_all_count", 0)
            self.download_all_btn.set_sensitive(n > 0)
            self.download_all_btn.get_child().set_label(f"Download All ({n:,})" if n else "Download All")
            self.download_all_btn.set_tooltip_text(
                f"Download the {n:,} episode{'s' if n != 1 else ''} not on this computer yet, about "
                f"{human_size(self._download_all_size)}. They continue after you close and reopen Podsnip."
                if n else "Every episode is already downloaded.")

    def _download_all(self):
        show = self._current_show()
        if show and show["feed_url"]:
            self.win.download_all(show["id"])

    def _stop_show_downloads(self):
        show = self._current_show()
        if show:
            self.win.dl.cancel_show(show["id"])

    # ------------------------------------------------------------------ show actions
    def _refresh_show(self):
        show = self._current_show()
        if show and show["feed_url"]:
            self.win.refresh_feed(show["id"])

    def _delete_show(self):
        show = self._current_show()
        if not show:
            return
        dlg = Adw.AlertDialog(heading=f"Remove “{show['title']}”?",
                              body="The show, its episodes, transcripts and saved clip markers are removed from "
                                   "the library. Downloaded and exported files stay on disk.")
        dlg.add_response("cancel", "Cancel")
        dlg.add_response("remove", "Remove")
        dlg.set_response_appearance("remove", Adw.ResponseAppearance.DESTRUCTIVE)
        dlg.set_default_response("cancel")

        def on_response(_d, response):
            if response == "remove":
                self.lib.delete_show(show["id"])
                self.show_id = ALL
                self.win.library_changed()
                self.win.toast(f"Removed “{show['title']}”.")

        dlg.connect("response", on_response)
        dlg.present(self.win)


def _badge(text: str, style: str, tooltip: str) -> Gtk.Widget:
    return Gtk.Label(label=text, css_classes=["caption-heading", style], valign=Gtk.Align.CENTER,
                     tooltip_text=tooltip, margin_end=4)


def _section_label(text: str) -> Gtk.Widget:
    return Gtk.Label(label=text, xalign=0, css_classes=["heading"], margin_top=6)
