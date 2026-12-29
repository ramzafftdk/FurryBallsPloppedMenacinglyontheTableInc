"""Episode downloads: a few at a time, remembered across restarts, resuming partial files."""

from __future__ import annotations

import os
import threading
from datetime import datetime

import gi

gi.require_version("Adw", "1")
from gi.repository import Adw, GLib  # noqa: E402

from .. import feeds, media  # noqa: E402
from ..util import safe_filename  # noqa: E402
from .common import escape, run_async  # noqa: E402

MAX_PARALLEL = 2       # bulk downloads at once; one you ask for directly always starts right away

# Listener "fraction" values besides 0..1 progress:
UNKNOWN = None         # downloading, size unknown
STOPPED = -1           # finished, failed or cancelled
WAITING = -2           # queued, not started yet


class DownloadManager:
    def __init__(self, win):
        self.win = win
        self.lib = win.lib
        self.active: dict[int, dict] = {}
        self.waiting: list[int] = []
        self.listeners: list = []               # listener(episode_id, fraction)
        self._show_of: dict[int, int] = {}
        self._closing = False
        self._reset_summary()

    # ------------------------------------------------------------------ state
    def state(self, episode_id: int) -> str | None:
        if episode_id in self.active:
            return "active"
        return "waiting" if episode_id in self.waiting else None

    def counts(self, show_id: int | None = None) -> tuple[int, int]:
        """(downloading now, waiting) — for one show, or everything."""
        if show_id is None:
            return len(self.active), len(self.waiting)
        mine = lambda i: self._show_of.get(i) == show_id  # noqa: E731
        return sum(map(mine, self.active)), sum(map(mine, self.waiting))

    def _reset_summary(self):
        self.done = 0
        self.failures: list[tuple[int, str, str, bool]] = []   # (episode id, title, reason, will retry)
        self.stopped = False
        self.disk_full = False

    def _notify(self, episode_id, fraction):
        if episode_id in self.active:
            self.active[episode_id]["fraction"] = fraction
        for cb in list(self.listeners):
            cb(episode_id, fraction)

    def paths(self, ep: dict):
        folder = self.win.settings.media_dir / safe_filename(ep["show_title"], 80)
        base = (ep["pub_date"][:10] + " " if ep["pub_date"] else "") + ep["title"]
        return folder, base

    @staticmethod
    def _on_disk(ep: dict) -> bool:
        return bool(ep["file_path"]) and os.path.exists(ep["file_path"])

    # ------------------------------------------------------------------ control
    def request(self, episode_id: int, open_after: dict | None = None):
        """Download one episode the user asked for: it starts now, ahead of any bulk downloads."""
        if episode_id in self.active:
            if open_after:
                self.active[episode_id]["open_after"] = open_after
            return
        ep = self.lib.get_episode(episode_id)
        if not ep or not ep["media_url"]:
            self.win.toast("This episode has no media to download.")
            return
        if episode_id in self.waiting:
            self.waiting.remove(episode_id)
        self.lib.queue_downloads([episode_id], priority=True)
        self._start(ep, bulk=False, open_after=open_after)

    def queue(self, episode_ids: list[int]) -> int:
        """Download many episodes, MAX_PARALLEL at a time. Returns how many were added."""
        new = [i for i in dict.fromkeys(episode_ids) if self.state(i) is None]
        if not new:
            return 0
        if not self.active and not self.waiting:
            self._reset_summary()
        self.lib.queue_downloads(new)
        for ep in map(self.lib.get_episode, new):
            if ep:
                self._show_of[ep["id"]] = ep["show_id"]
        self.waiting += new
        for i in new:
            self._notify(i, WAITING)
        self._pump()
        return len(new)

    def resume_saved(self):
        """At startup: carry on with downloads that were waiting or unfinished when Podsnip closed."""
        todo, finished = [], []
        for eid in self.lib.queued_downloads():
            ep = self.lib.get_episode(eid)
            if not ep or not ep["media_url"] or self._on_disk(ep):
                finished.append(eid)
            elif self.state(eid) is None:
                todo.append(ep)
        self.lib.unqueue_downloads(finished)
        if not todo:
            return False
        self._reset_summary()
        for ep in todo:
            self._show_of[ep["id"]] = ep["show_id"]
            self.waiting.append(ep["id"])
            self._notify(ep["id"], WAITING)
        n = len(todo)
        toast = Adw.Toast(title=f"Resuming {n} download{'s' if n != 1 else ''} from last time.",
                          button_label="Stop All", timeout=8)
        toast.connect("button-clicked", lambda *_: self.cancel_all())
        self.win.toasts.add_toast(toast)
        self._pump()
        return False

    def cancel(self, episode_id: int):
        """Stop one download for good (the partial file is deleted)."""
        self._cancel_many([episode_id])

    def cancel_show(self, show_id: int):
        self._cancel_many([i for i in [*self.active, *self.waiting] if self._show_of.get(i) == show_id])

    def cancel_all(self):
        self._cancel_many([*self.active, *self.waiting])

    def _cancel_many(self, ids: list[int]):
        if not ids:
            return
        self.stopped = True
        dropped = [i for i in ids if i in self.waiting]
        self.waiting = [i for i in self.waiting if i not in set(dropped)]
        self.lib.unqueue_downloads(dropped)
        for i in dropped:
            self._notify(i, STOPPED)
        for i in ids:
            rec = self.active.get(i)
            if rec:
                rec["discard"] = True
                rec["cancel"].set()                 # the worker stops; failed() cleans up
        if not self.active and not self.waiting:
            self._finish_session()

    def shutdown(self):
        """Podsnip is closing: stop transfers but keep the queue and partial files for next time."""
        self._closing = True
        self.listeners.clear()
        for rec in self.active.values():
            rec["cancel"].set()

    # ------------------------------------------------------------------ work
    def _pump(self):
        if self._closing:
            return
        while self.waiting and len(self.active) < MAX_PARALLEL:
            eid = self.waiting.pop(0)
            ep = self.lib.get_episode(eid)
            if not ep or not ep["media_url"] or self._on_disk(ep):
                self.lib.unqueue_downloads([eid])
                self._notify(eid, STOPPED)
                continue
            self._start(ep, bulk=True)
        if not self.active and not self.waiting:
            self._finish_session()

    def _start(self, ep: dict, bulk: bool, open_after: dict | None = None):
        eid = ep["id"]
        cancel = threading.Event()
        rec = {"fraction": 0.0, "cancel": cancel, "open_after": open_after, "discard": False, "bulk": bulk,
               "last": None, "title": ep["title"]}
        self.active[eid] = rec
        self._show_of[eid] = ep["show_id"]
        self._notify(eid, 0.0)
        folder, base = self.paths(ep)

        def progress(frac, done):
            key = round(frac * 200) if frac is not None else done >> 20
            if key != rec["last"]:
                rec["last"] = key
                GLib.idle_add(lambda: (eid in self.active and self._notify(eid, frac), False)[1])

        def work():
            path = feeds.download_file(ep["media_url"], folder, base, progress, cancel)
            try:
                info = media.probe(str(path))
            except media.MediaError:
                info = None
            return path, info

        run_async(work, on_done=lambda result: self._finished(ep, rec, result),
                  on_error=lambda e: self._failed(ep, rec, e))

    def _finished(self, ep: dict, rec: dict, result):
        eid = ep["id"]
        path, info = result
        self.active.pop(eid, None)
        fields = {"file_path": str(path), "downloaded_at": datetime.now().isoformat(timespec="seconds")}
        if info:
            fields.update(duration=info.duration, has_video=int(info.has_video))
        self.lib.update_episode(eid, **fields)
        self.lib.unqueue_downloads([eid])
        if self._closing:
            return
        self._notify(eid, STOPPED)
        self._episode_changed(eid)
        if rec["bulk"]:
            self.done += 1
        elif rec["open_after"] is not None:
            self.win.open_episode(eid, **rec["open_after"])
        else:
            t = Adw.Toast(title=escape(f"Downloaded “{ep['title']}”"), button_label="Clip It", timeout=6)
            t.connect("button-clicked", lambda *_: self.win.open_episode(eid))
            self.win.toasts.add_toast(t)
        self._pump()

    def _failed(self, ep: dict, rec: dict, e: Exception):
        eid = ep["id"]
        self.active.pop(eid, None)
        folder, base = self.paths(ep)
        if self._closing:
            return                                      # queue entry and partial file stay for next time
        if isinstance(e, feeds.Cancelled):
            if rec["discard"]:
                feeds.discard_partial(folder, base)
                self.lib.unqueue_downloads([eid])
        else:
            retry = isinstance(e, feeds.DownloadError) and e.transient
            if not retry:                               # gone for good: forget it
                feeds.discard_partial(folder, base)
                self.lib.unqueue_downloads([eid])
            if isinstance(e, feeds.DownloadError) and e.disk_full:
                self._pause_for_disk_full()
            elif rec["bulk"]:
                self.failures.append((eid, ep["title"], str(e), retry))
            else:
                note = " Podsnip will try again next time it starts." if retry else ""
                self.win.toast(f"Download failed: {e}{note}", timeout=8)
        self._notify(eid, STOPPED)
        self._episode_changed(eid)
        self._pump()

    def _pause_for_disk_full(self):
        """Keep everything queued (and partial files) but stop until Podsnip is restarted."""
        if self.disk_full:
            return
        self.disk_full = True
        waiting, self.waiting = self.waiting, []
        for i in waiting:
            self._notify(i, STOPPED)
        for rec in self.active.values():
            rec["cancel"].set()                         # not discarded: they resume later

    def _episode_changed(self, eid: int):
        self.win.library_page.episode_changed(eid)
        self.win.editor_page.reload_episode_record()

    def _finish_session(self):
        n, failures = self.done, list(self.failures)
        if self.disk_full:
            self.win._alert("The Disk Is Full",
                            "Downloads are paused. Free up some space, then reopen Podsnip and they'll "
                            "continue where they stopped.")
        elif n or failures or self.stopped:
            done = f"Downloaded {n} episode{'s' if n != 1 else ''}."
            if self.stopped:
                done = f"Stopped downloading. {done}" if n else "Stopped downloading."
            if failures:
                retry = [f for f in failures if f[3]]
                toast = Adw.Toast(title=escape(f"{done} {len(failures)} couldn't be downloaded."), timeout=12,
                                  button_label="Retry" if retry else "Details")
                if retry:
                    toast.connect("button-clicked", lambda *_: self.queue([f[0] for f in retry]))
                else:
                    toast.connect("button-clicked", lambda *_: self._show_failures(failures))
                self.win.toasts.add_toast(toast)
            else:
                self.win.toast(done, timeout=6)
        self._reset_summary()
        for cb in list(self.listeners):
            cb(None, STOPPED)

    def _show_failures(self, failures):
        body = "\n\n".join(f"{title}\n{reason}" for _i, title, reason, _r in failures)
        dlg = Adw.AlertDialog(heading="Some Episodes Weren't Downloaded", body=body)
        dlg.add_response("ok", "OK")
        dlg.present(self.win)
