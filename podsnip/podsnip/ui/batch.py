"""Transcribe many episodes one after another in the background (Library → Downloaded → Transcribe All).

The batch is saved as it goes, so closing Podsnip doesn't lose it: the next start carries on, and the
episode that was being transcribed continues from where it stopped rather than from the beginning.
"""

from __future__ import annotations

import os
import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from .. import feeds, transcript  # noqa: E402
from ..util import lower_thread_priority  # noqa: E402
from .common import escape, run_async  # noqa: E402


def resumable_transcription(lib, ep: dict, model: str):
    """Worker thread: the saved progress on this episode, if it was made with this model from this
    same file (else it's dropped), and a ProgressSaver that keeps saving it."""
    model = model or "base"
    try:
        size = os.path.getsize(ep["file_path"])
    except OSError:
        size = -1
    saved = lib.get_partial_transcript(ep["id"])
    resume = None
    if saved and saved["model"] == model and saved["file_size"] == size:
        resume = [transcript.Segment(*s) for s in saved["segments"]]
    elif saved:
        lib.clear_partial_transcript(ep["id"])
    saver = transcript.ProgressSaver(lambda segs: lib.save_partial_transcript(
        ep["id"], model, size, [(s.start, s.end, s.text) for s in segs]))
    return resume, saver


class TranscriptionQueue:
    """Runs one transcription at a time so the computer stays usable.

    Listeners are called on the main thread as listener(episode_id | None) whenever something
    changes: progress of an episode, an episode finishing, or the whole batch starting/ending.
    """

    def __init__(self, win):
        self.win = win
        self.queue: list[int] = []
        self.current: int | None = None
        self.current_title = ""
        self.fraction: float | None = None
        self.cancel: threading.Event | None = None
        self.listeners: list = []
        self._reset_counts()
        self._inhibit = 0
        self._pm_cookie = None
        self._saver: transcript.ProgressSaver | None = None
        self._closing = False

    # ------------------------------------------------------------------ state
    @property
    def running(self) -> bool:
        return self.current is not None or bool(self.queue)

    def state(self, episode_id: int) -> str | None:
        if episode_id == self.current:
            return "running"
        return "queued" if episode_id in self.queue else None

    def position(self) -> tuple[int, int]:
        """(number of the episode being worked on, total in this batch)."""
        return self.finished + (1 if self.current is not None else 0), self.total

    def _reset_counts(self):
        self.total = 0
        self.finished = 0
        self.succeeded = 0
        self.failures: list[tuple[str, str]] = []
        self.stopped = False

    # ------------------------------------------------------------------ control
    def engine_ready(self) -> bool:
        """True if a speech-to-text engine can run; otherwise explain what's missing."""
        settings = self.win.settings
        backends = transcript.available_backends()
        backend = settings["whisper_backend"]
        if not backends or (backend != "auto" and backend not in backends):
            self.win.show_transcription_help()
            return False
        if backend in ("auto", "whisper.cpp") and list(backends) == ["whisper.cpp"] and \
                not settings["whisper_cpp_model"]:
            self.win.toast("whisper.cpp needs a model file — choose one in Preferences.")
            return False
        return True

    def start(self, episode_ids: list[int]) -> int:
        """Queue episodes (skipping ones already queued). Returns how many were added."""
        new = [i for i in dict.fromkeys(episode_ids) if self.state(i) is None]
        if not new:
            return 0
        if not self.running:
            self._reset_counts()
            self._block_sleep()
        self.win.lib.queue_transcriptions(new)          # so the batch survives closing Podsnip
        self.queue += new
        self.total += len(new)
        if self.current is None:
            self._next()
        self._notify(None)
        return len(new)

    def resume_saved(self):
        """At startup: carry on with a batch that was running when Podsnip was closed."""
        lib = self.win.lib
        ids = lib.queued_transcriptions()
        if not ids or self.running:
            return False
        todo = []
        for eid in ids:
            ep = lib.get_episode(eid)
            if ep and not ep["has_transcript"] and ep["file_path"] and os.path.exists(ep["file_path"]):
                todo.append(eid)
        lib.unqueue_transcriptions([i for i in ids if i not in todo])
        backends = transcript.available_backends()
        settings = self.win.settings
        if not todo or not backends or (list(backends) == ["whisper.cpp"] and not settings["whisper_cpp_model"]):
            return False                                 # nothing left, or no engine yet: keep it for later
        n = self.start(todo)
        if n:
            toast = Adw.Toast(title=f"Resuming {n} transcription{'s' if n != 1 else ''} from last time.",
                              button_label="Stop", timeout=8)
            toast.connect("button-clicked", lambda *_: self.stop())
            self.win.toasts.add_toast(toast)
        return False

    def shutdown(self):
        """The window is closing: save how far the current episode got and stop. The batch stays
        saved, so the next start carries on."""
        self._closing = True
        self._allow_sleep()
        self.listeners.clear()
        if self._saver:
            self._saver.save()
        self.queue.clear()
        if self.cancel:
            self.cancel.set()

    def stop(self):
        if not self.running:
            return
        self.stopped = True
        self.queue.clear()
        self.win.lib.unqueue_transcriptions()           # stopped on purpose: don't resume next time
        if self.cancel:
            self.cancel.set()
        self._notify(None)

    # ------------------------------------------------------------------ sleep
    _PM = ("org.freedesktop.PowerManagement", "/org/freedesktop/PowerManagement/Inhibit",
           "org.freedesktop.PowerManagement.Inhibit")

    def _block_sleep(self):
        """Keep the computer awake while a batch runs (long batches can take hours)."""
        reason = "Transcribing podcast episodes"
        self._inhibit = self.win.get_application().inhibit(self.win, Gtk.ApplicationInhibitFlags.SUSPEND, reason)
        try:   # XFCE, KDE and others listen here; the block also ends by itself if Podsnip quits
            bus = Gio.bus_get_sync(Gio.BusType.SESSION)
            res = bus.call_sync(self._PM[0], self._PM[1], self._PM[2], "Inhibit",
                                GLib.Variant("(ss)", ("Podsnip", reason)), GLib.VariantType("(u)"),
                                Gio.DBusCallFlags.NONE, 2000)
            self._pm_cookie = res.unpack()[0]
        except GLib.Error:
            self._pm_cookie = None

    def _allow_sleep(self):
        if self._inhibit:
            self.win.get_application().uninhibit(self._inhibit)
            self._inhibit = 0
        if self._pm_cookie is not None:
            try:
                Gio.bus_get_sync(Gio.BusType.SESSION).call_sync(
                    self._PM[0], self._PM[1], self._PM[2], "UnInhibit", GLib.Variant("(u)", (self._pm_cookie,)),
                    None, Gio.DBusCallFlags.NONE, 2000)
            except GLib.Error:
                pass
            self._pm_cookie = None

    # ------------------------------------------------------------------ work
    def _notify(self, episode_id):
        for cb in list(self.listeners):
            cb(episode_id)

    def _next(self):
        while self.queue:
            eid = self.queue.pop(0)
            ep = self.win.lib.get_episode(eid)
            editor = self.win.editor_page
            busy_in_editor = editor.stt_cancel is not None and editor.episode and editor.episode["id"] == eid
            if (not ep or ep["has_transcript"] or busy_in_editor or not ep["file_path"]
                    or not os.path.exists(ep["file_path"])):
                self.total -= 1          # nothing to do for this one
                self.win.lib.unqueue_transcriptions([eid])
                self._notify(eid)
                continue
            self._run(ep)
            return
        self._finish()

    def _run(self, ep: dict):
        eid = ep["id"]
        settings = self.win.settings
        cancel = threading.Event()
        self.current, self.current_title, self.fraction, self.cancel = eid, ep["title"], None, cancel
        self._notify(eid)

        def progress(f):
            def apply():
                if self.current == eid:
                    self.fraction = f
                    self._notify(eid)
                return False
            GLib.idle_add(apply)

        def work():
            if ep.get("transcript_url"):
                # The publisher's own transcript is exact and instant; use it when the feed has one.
                try:
                    data = feeds.fetch_bytes(ep["transcript_url"])
                    segs = transcript.parse_transcript(data, ep.get("transcript_type") or ep["transcript_url"])
                    if segs:
                        return segs
                except Exception:  # noqa: BLE001 - fall back to speech-to-text
                    pass
            if cancel.is_set():
                raise transcript.TranscriptError("Transcription cancelled.")
            lower_thread_priority()                     # keep the window quick while all cores work
            resume, saver = resumable_transcription(self.win.lib, ep, settings["whisper_model"])
            self._saver = saver
            return transcript.transcribe(ep["file_path"], settings["whisper_backend"], settings["whisper_model"],
                                         settings["whisper_cpp_model"], ep["duration"] or 0, progress, cancel,
                                         keep_model=True, resume=resume, checkpoint=saver)

        def done(segs):
            if self._closing:                           # finished just as Podsnip closed: keep it
                if segs:
                    self.win.lib.set_segments(eid, segs)
                    self.win.lib.unqueue_transcriptions([eid])
                return
            if segs:
                self.win.lib.set_segments(eid, segs)
                self.succeeded += 1
            else:
                self.failures.append((ep["title"], "no speech was found"))
            self._episode_finished(eid)

        def failed(e):
            if self._closing:
                return                                  # stays queued; progress was saved
            if not cancel.is_set():
                self.failures.append((ep["title"], str(e)))
            self._episode_finished(eid)

        run_async(work, on_done=done, on_error=failed)

    def _episode_finished(self, eid: int):
        self.finished += 1
        self.current, self.cancel, self.fraction, self._saver = None, None, None, None
        self.win.lib.unqueue_transcriptions([eid])
        self.win.library_page.episode_changed(eid)
        editor = self.win.editor_page
        if editor.episode and editor.episode["id"] == eid:
            editor.reload_episode_record()
            editor._load_transcript()
        self._notify(eid)
        self._next()

    def _finish(self):
        self.win.lib.unqueue_transcriptions()
        transcript.release_models()
        self._allow_sleep()
        self.win.library_changed()
        n = self.succeeded
        done = f"{n} episode{'s' if n != 1 else ''}"
        if not n and not self.failures and not self.stopped:
            self._notify(None)
            return                                   # everything was skipped; nothing to report
        if self.stopped:
            message = f"Stopped. Transcribed {done}." if n else "Stopped transcribing."
        elif self.failures and not n:
            message = "Couldn't transcribe the episodes."
        else:
            message = f"Transcribed {done}."
        if self.failures:
            message += f" {len(self.failures)} failed."
            toast = Adw.Toast(title=escape(message), timeout=10, button_label="Details")
            failures = list(self.failures)
            toast.connect("button-clicked", lambda *_: self._show_failures(failures))
            self.win.toasts.add_toast(toast)
        else:
            self.win.toast(message, timeout=6)
        self._notify(None)

    def _show_failures(self, failures):
        body = "\n\n".join(f"{title}\n{reason}" for title, reason in failures)
        dlg = Adw.AlertDialog(heading="Some Episodes Weren't Transcribed", body=body)
        dlg.add_response("ok", "OK")
        dlg.present(self.win)
