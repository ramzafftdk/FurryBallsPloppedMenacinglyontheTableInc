"""Search public archives for missing and deleted episodes (Library → a show → Missing → Search Archives)."""

from __future__ import annotations

import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

from .. import archives, feeds  # noqa: E402
from ..util import format_duration, free_space, human_size  # noqa: E402
from .common import escape, icon_button, run_async  # noqa: E402


def open_web(win, url: str):
    Gtk.UriLauncher.new(url).launch(win, None, None)


class ArchiveFinder:
    """Runs one archive search at a time in the background and offers what it found."""

    def __init__(self, win):
        self.win = win
        self.lib = win.lib
        self.cancel: threading.Event | None = None
        self.status = ""
        self.fraction = 0.0
        self.listeners: list = []           # called with no arguments when something changed

    @property
    def running(self) -> bool:
        return self.cancel is not None

    def _notify(self):
        for fn in list(self.listeners):
            fn()

    def start(self, show_ids: list[int]):
        shows = [s for s in (self.lib.get_show(i) for i in show_ids) if s and s["feed_url"]]
        if self.running or not shows:
            return
        cancel = self.cancel = threading.Event()
        self.status, self.fraction = "Starting…", 0.0
        self._notify()

        def work():
            reports = []
            for n, show in enumerate(shows):
                prefix = f"{show['title']}: " if len(shows) > 1 else ""

                def progress(text, fraction, n=n, prefix=prefix):
                    GLib.idle_add(self._progress, cancel, prefix + text, (n + fraction) / len(shows))

                reports.append(archives.search(show, self.lib.list_episodes(show["id"]), progress, cancel))
            return reports

        run_async(work, on_done=lambda reports: self._done(cancel, reports),
                  on_error=lambda e: self._failed(cancel, e))

    def _progress(self, cancel, text, fraction):
        if self.cancel is cancel and not cancel.is_set():
            self.status, self.fraction = text, fraction
            self._notify()
        return False

    def stop(self):
        if self.cancel:
            self.cancel.set()
            self.status = "Stopping…"
            self._notify()

    def shutdown(self):
        """The window is closing."""
        self.listeners.clear()
        if self.cancel:
            self.cancel.set()

    def _end(self, cancel) -> bool:
        if self.cancel is not cancel:
            return False
        self.cancel = None
        self._notify()
        return True

    def _failed(self, cancel, error):
        if self._end(cancel) and not isinstance(error, feeds.Cancelled):
            self.win.toast(f"The archive search failed: {error}", timeout=8)

    def _done(self, cancel, reports: list[archives.Report]):
        stopped = cancel.is_set()
        if not self._end(cancel) or stopped:
            return
        for r in reports:
            notes = [(g["id"], "skipped", "") for g in r.skipped]
            if not r.problems:                          # an archive that was down proves nothing
                notes += [(u["gap"]["id"], "unfound", u["title"] if u["title"] != u["gap"]["title"] else "")
                          for u in r.unfound if u["gap"]]
            self.lib.set_gap_notes(r.show["id"], notes)
        self.win.library_changed()
        ResultsDialog(self.win, reports).present(self.win)


class ResultsDialog(Adw.Dialog):
    """What the search found, with a tick box for each episode."""

    def __init__(self, win, reports: list[archives.Report]):
        found = sum(len(r.found) for r in reports)
        super().__init__(title="Archive Search", content_width=720, content_height=680)
        self.win = win
        self.reports = reports
        self.checks: list[tuple[Gtk.CheckButton, int, archives.Found]] = []

        view = Adw.ToolbarView()
        view.add_top_bar(Adw.HeaderBar())
        page = Adw.PreferencesPage()
        view.set_content(page)
        many = len(reports) > 1

        problems = sorted({p for r in reports for p in r.problems})
        if problems:
            banner = Adw.Banner(title=f"{' and '.join(problems)} didn't answer some requests, so this may be "
                                      "incomplete. Try again later.", revealed=True)
            view.add_top_bar(banner)

        for r in reports:
            name = f"{r.show['title']}: " if many else ""
            if r.found:
                group = Adw.PreferencesGroup(
                    title=escape(f"{name}Found ({len(r.found)})"),
                    description="Each has been checked for working audio. Untick any you don't want.")
                for f in r.found:
                    group.add(self._found_row(r, f))
                page.add(group)
            if r.more_extras:
                group = Adw.PreferencesGroup(description=f"There are {r.more_extras:,} more deleted episodes. Add "
                                                         "these, then search again to get the next ones.")
                page.add(group)
            if r.unfound:
                group = Adw.PreferencesGroup(
                    title=escape(f"{name}Not Found ({len(r.unfound)})"),
                    description="No working copy in these archives. A web search may turn one up.")
                for u in r.unfound:
                    group.add(self._unfound_row(r, u))
                page.add(group)
            if r.skipped:
                group = Adw.PreferencesGroup(
                    title=escape(f"{name}Probably Never Published ({len(r.skipped)})"),
                    description="A copy of the feed from that time lists the episodes before and after, "
                                "but not these numbers.")
                for g in r.skipped:
                    group.add(Adw.ActionRow(title=escape(g["title"]), subtitle=escape(
                        f"between {g['label']}{g['older_number']} and {g['label']}{g['newer_number']}")))
                page.add(group)
        if not any(r.found or r.unfound or r.skipped for r in reports):
            page.add(Adw.PreferencesGroup(title="Nothing to Add", description=(
                "The archives don't list any episodes that your library doesn't have.")))

        if found:
            bar = Gtk.Box(spacing=8, margin_top=10, margin_bottom=10, margin_start=16, margin_end=16)
            self.summary = Gtk.Label(xalign=0, hexpand=True, css_classes=["dim-label"], wrap=True)
            bar.append(self.summary)
            self.add_btn = Gtk.Button(label="Add Only", valign=Gtk.Align.CENTER,
                                      tooltip_text="Add them to the library without downloading them yet")
            self.add_btn.connect("clicked", lambda *_: self._add(download=False))
            bar.append(self.add_btn)
            self.download_btn = Gtk.Button(label="Add and Download", valign=Gtk.Align.CENTER,
                                           css_classes=["suggested-action"])
            self.download_btn.connect("clicked", lambda *_: self._add(download=True))
            bar.append(self.download_btn)
            view.add_bottom_bar(bar)
            self._update_summary()
        self.set_child(view)

    def _found_row(self, report, f: archives.Found) -> Gtk.Widget:
        bits = [f.pub_date[:10], format_duration(f.duration) if f.duration else "",
                human_size(f.media_size) if f.media_size else "", f.source]
        if not f.sure:
            bits.append("check that it's the right episode")
        row = Adw.ActionRow(title=escape(f.title), subtitle=escape("  ·  ".join(b for b in bits if b)))
        row.set_title_lines(2)
        check = Gtk.CheckButton(active=f.sure, valign=Gtk.Align.CENTER)
        check.connect("toggled", lambda *_: self._update_summary())
        row.add_prefix(check)
        row.set_activatable_widget(check)
        if f.page_url:
            row.add_suffix(icon_button("web-browser-symbolic", "Look at it in your browser",
                                       lambda *_: open_web(self.win, f.page_url), css="flat"))
        self.checks.append((check, report.show["id"], f))
        return row

    def _unfound_row(self, report, u: dict) -> Gtk.Widget:
        row = Adw.ActionRow(title=escape(u["title"]), subtitle=escape(u["pub_date"][:10]))
        row.set_title_lines(2)
        btn = Gtk.Button(label="Search the Web", valign=Gtk.Align.CENTER, css_classes=["flat"])
        btn.connect("clicked", lambda *_: open_web(self.win, archives.web_search_url(report.show["title"], u["title"])))
        row.add_suffix(btn)
        return row

    def _ticked(self):
        return [(sid, f) for check, sid, f in self.checks if check.get_active()]

    def _update_summary(self):
        if not hasattr(self, "summary"):
            return                                      # rows are still being added
        ticked = self._ticked()
        size = sum(f.media_size for _sid, f in ticked)
        text = f"{len(ticked)} of {len(self.checks)} ticked  ·  {human_size(size)}" if ticked else "None ticked"
        free = free_space(self.win.settings.media_dir)
        if free is not None and size > free:
            text += f"  ·  only {human_size(free)} free on the disk"
        self.summary.set_text(text)
        self.add_btn.set_sensitive(bool(ticked))
        self.download_btn.set_sensitive(bool(ticked))

    def _add(self, download: bool):
        by_show: dict[int, list] = {}
        for sid, f in self._ticked():
            by_show.setdefault(sid, []).append(f)
        ids = [i for sid, found in by_show.items() for i in self.win.lib.add_found_episodes(sid, found)]
        self.close()
        self.win.library_changed()
        n = len(ids)
        if download:
            self.win.dl.queue(ids)
            self.win.toast(f"Added {n} episode{'s' if n != 1 else ''}. Downloading now.")
        else:
            self.win.toast(f"Added {n} episode{'s' if n != 1 else ''} to the library.")
