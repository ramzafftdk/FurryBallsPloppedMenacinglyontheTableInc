"""Playback engine.

ffmpeg decodes any format it understands; raw PCM goes to a small GStreamer pipeline
(appsrc -> audio sink) which also provides the playback clock, and raw RGB frames are
paced against that clock and handed to the UI as Gdk textures. Seeking restarts the
decoders at the new position, which keeps the design simple and works with every codec
ffmpeg supports, regardless of which GStreamer plugins are installed.
"""

from __future__ import annotations

import os
import subprocess
import threading
import time

import gi

gi.require_version("Gst", "1.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, GLib, Gst  # noqa: E402

from . import media  # noqa: E402
from .media import FFMPEG, MediaInfo  # noqa: E402

AUDIO_RATE = 48000
CHANNELS = 2
BYTES_PER_SEC = AUDIO_RATE * CHANNELS * 2
PREVIEW_MAX = (960, 540)
PREVIEW_MAX_FPS = 30


def _kill(proc: subprocess.Popen | None):
    if proc is None:
        return
    try:
        if proc.poll() is None:
            proc.kill()
        proc.wait(timeout=2)
    except (OSError, subprocess.TimeoutExpired):
        pass


class _Session:
    """One continuous run of playback starting at `start`. Seeking creates a new session."""

    def __init__(self, player: "Player", start: float):
        self.player = player
        self.path = player.path
        self.info: MediaInfo = player.info
        self.start_t = start
        self.stopped = threading.Event()
        self.ended = False
        self.error: str | None = None
        self.pipeline = None
        self.src = None
        self.t0 = 0.0
        self._last_clock = start
        self._procs: list[subprocess.Popen] = []
        self._bus = None

    # ------------------------------------------------------------------ lifecycle
    def start(self):
        if self.info.has_audio:
            sink = os.environ.get("PODSNIP_AUDIO_SINK", "autoaudiosink")
            self.pipeline = Gst.parse_launch(
                "appsrc name=src format=time is-live=false block=true "
                f"max-bytes={BYTES_PER_SEC // 2} ! audioconvert ! audioresample ! "
                f"volume name=vol volume={self.player.volume:.3f} ! {sink}")
            self.src = self.pipeline.get_by_name("src")
            self.src.set_property("caps", Gst.Caps.from_string(
                f"audio/x-raw,format=S16LE,layout=interleaved,rate={AUDIO_RATE},channels={CHANNELS}"))
            self._bus = self.pipeline.get_bus()
            self._bus.add_signal_watch()
            self._bus.connect("message", self._on_bus)
            proc = subprocess.Popen(
                [FFMPEG, "-nostdin", "-v", "error", "-ss", f"{self.start_t:.3f}", "-i", self.path,
                 "-map", "0:a:0", "-vn", "-ac", str(CHANNELS), "-ar", str(AUDIO_RATE), "-f", "s16le",
                 "-acodec", "pcm_s16le", "pipe:1"],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
            self._procs.append(proc)
            threading.Thread(target=self._feed_audio, args=(proc,), daemon=True).start()
            self.pipeline.set_state(Gst.State.PLAYING)
        self.t0 = time.monotonic()
        if self.info.has_video:
            threading.Thread(target=self._video_loop, daemon=True).start()

    def stop(self):
        self.stopped.set()
        pipeline, self.pipeline = self.pipeline, None
        if pipeline is not None:
            if self._bus is not None:
                self._bus.remove_signal_watch()
            pipeline.set_state(Gst.State.NULL)
        for proc in self._procs:
            threading.Thread(target=_kill, args=(proc,), daemon=True).start()

    def set_volume(self, value: float):
        pipeline = self.pipeline
        if pipeline is not None:
            vol = pipeline.get_by_name("vol")
            if vol is not None:
                vol.set_property("volume", float(value))

    # ------------------------------------------------------------------ clock
    def clock(self) -> float:
        pipeline = self.pipeline
        if self.info.has_audio:
            if pipeline is not None:
                ok, pos = pipeline.query_position(Gst.Format.TIME)
                if ok and pos >= 0:
                    self._last_clock = self.start_t + pos / Gst.SECOND
            return self._last_clock
        return self.start_t + (time.monotonic() - self.t0)

    # ------------------------------------------------------------------ workers
    def _on_bus(self, _bus, msg):
        if msg.type == Gst.MessageType.EOS:
            self.ended = True
        elif msg.type == Gst.MessageType.ERROR:
            err, _dbg = msg.parse_error()
            self.error = err.message
            self.ended = True

    def _feed_audio(self, proc: subprocess.Popen):
        chunk = BYTES_PER_SEC // 20          # 50 ms
        offset = 0
        src = self.src
        try:
            while not self.stopped.is_set():
                data = proc.stdout.read(chunk)
                if not data:
                    break
                buf = Gst.Buffer.new_wrapped(data)
                buf.pts = offset * Gst.SECOND // BYTES_PER_SEC
                buf.duration = len(data) * Gst.SECOND // BYTES_PER_SEC
                offset += len(data)
                if src.emit("push-buffer", buf) != Gst.FlowReturn.OK:
                    return
            if not self.stopped.is_set():
                src.emit("end-of-stream")
        finally:
            _kill(proc)

    def _video_loop(self):
        w, h = self.player.frame_size
        fps = min(self.info.fps or 25, PREVIEW_MAX_FPS)
        frame_bytes = w * h * 3
        proc = subprocess.Popen(
            [FFMPEG, "-nostdin", "-v", "error", "-ss", f"{self.start_t:.3f}", "-i", self.path, "-map", "0:v:0",
             "-an", "-sn", "-vf", f"fps={fps:.3f},scale={w}:{h}:flags=bilinear,setsar=1", "-f", "rawvideo",
             "-pix_fmt", "rgb24", "pipe:1"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
            bufsize=frame_bytes * 2)
        self._procs.append(proc)
        if self.stopped.is_set():
            _kill(proc)
            return
        index = 0
        try:
            while not self.stopped.is_set():
                data = proc.stdout.read(frame_bytes)
                if len(data) < frame_bytes:
                    break
                due = self.start_t + index / fps
                index += 1
                while not self.stopped.is_set():
                    now = self.clock()
                    if now >= due - 0.008:
                        break
                    time.sleep(min(due - now, 0.02))
                if self.stopped.is_set():
                    break
                if self.clock() - due > 2.5 / fps and index > 1:
                    continue                  # running late: drop this frame
                self.player._post_frame(self, data, w, h)
        finally:
            _kill(proc)
        if not self.info.has_audio and not self.stopped.is_set():
            self.ended = True


class Player:
    """Callbacks run on the GTK main thread:
    on_position(seconds), on_frame(Gdk.Texture), on_state(playing: bool), on_error(message)."""

    def __init__(self, on_position=None, on_frame=None, on_state=None, on_error=None):
        Gst.init(None)
        self.on_position = on_position
        self.on_frame = on_frame
        self.on_state = on_state
        self.on_error = on_error
        self.path: str | None = None
        self.info: MediaInfo | None = None
        self.position = 0.0
        self.playing = False
        self.stop_at: float | None = None
        self.volume = 1.0
        self.frame_size = (0, 0)
        self._session: _Session | None = None
        self._timer = 0
        self._frame_lock = threading.Lock()
        self._pending_frame = None
        self._still_lock = threading.Lock()
        self._still_busy = False
        self._still_next: float | None = None
        self._still_gen = 0

    # ------------------------------------------------------------------ public API
    @property
    def duration(self) -> float:
        return self.info.duration if self.info else 0.0

    def load(self, path: str, info: MediaInfo):
        self.stop()
        self.path, self.info = path, info
        self.position = 0.0
        self.frame_size = media.fit_size(info.width, info.height, *PREVIEW_MAX) if info.has_video else (0, 0)
        self._emit_position()
        self.request_still(0.0)

    def unload(self):
        self.stop()
        self.path = self.info = None

    def play(self, start: float | None = None, stop_at: float | None = None):
        if not self.path:
            return
        start = self.position if start is None else start
        if self.duration and start >= self.duration - 0.05:
            start = 0.0
        start = max(0.0, start)
        self._end_session()
        self.stop_at = stop_at if stop_at is not None and stop_at > start else None
        self.position = start
        self._session = _Session(self, start)
        self._session.start()
        self.playing = True
        if not self._timer:
            self._timer = GLib.timeout_add(33, self._tick)
        self._emit_state()

    def pause(self):
        if not self.playing:
            return
        if self._session:
            self.position = min(self._session.clock(), self.duration or 1e12)
        self._end_session()
        self.playing = False
        self.stop_at = None
        self._emit_position()
        self._emit_state()

    def toggle(self):
        self.pause() if self.playing else self.play()

    def seek(self, t: float):
        if not self.path:
            return
        t = max(0.0, min(t, self.duration or t))
        if self.playing:
            keep = self.stop_at if self.stop_at is not None and t < self.stop_at else None
            self.play(t, keep)
        else:
            self.position = t
            self._emit_position()
            self.request_still(t)

    def set_volume(self, value: float):
        self.volume = max(0.0, min(float(value), 2.0))
        if self._session:
            self._session.set_volume(self.volume)

    def stop(self):
        self._end_session()
        if self.playing:
            self.playing = False
            self._emit_state()

    # ------------------------------------------------------------------ internals
    def _end_session(self):
        if self._session is not None:
            self._session.stop()
            self._session = None

    def _emit_position(self):
        if self.on_position:
            self.on_position(self.position)

    def _emit_state(self):
        if self.on_state:
            self.on_state(self.playing)

    def _tick(self):
        s = self._session
        if not self.playing or s is None:
            self._timer = 0
            return False
        self.position = s.clock()
        finished = False
        if self.stop_at is not None and self.position >= self.stop_at:
            self.position = self.stop_at
            finished = True
        elif s.ended:
            if s.error and self.on_error:
                self.on_error(s.error)
            self.position = min(self.position, self.duration) if self.duration else self.position
            finished = True
        if finished:
            self._end_session()
            self.playing = False
            self.stop_at = None
            self._timer = 0
            self._emit_position()
            self._emit_state()
            return False
        self._emit_position()
        return True

    def _post_frame(self, session: _Session, data: bytes, w: int, h: int):
        """Called from the video thread; coalesces frames so a busy UI never queues a backlog."""
        with self._frame_lock:
            schedule = self._pending_frame is None
            self._pending_frame = (session, data, w, h)
        if schedule:
            GLib.idle_add(self._deliver_frame, priority=GLib.PRIORITY_HIGH_IDLE)

    def _deliver_frame(self):
        with self._frame_lock:
            pending, self._pending_frame = self._pending_frame, None
        if pending is None:
            return False
        session, data, w, h = pending
        if session is self._session and self.on_frame:
            self.on_frame(_texture(data, w, h))
        return False

    def request_still(self, t: float):
        """Show the video frame at t while paused (debounced, newest request wins)."""
        if not self.info or not self.info.has_video:
            return
        with self._still_lock:
            self._still_gen += 1
            self._still_next = t
            if self._still_busy:
                return
            self._still_busy = True
        threading.Thread(target=self._still_worker, daemon=True).start()

    def _still_worker(self):
        while True:
            with self._still_lock:
                t, self._still_next = self._still_next, None
                gen = self._still_gen
                if t is None:
                    self._still_busy = False
                    return
            path, (w, h) = self.path, self.frame_size
            if not path or not w:
                continue
            data = media.grab_frame(path, t, w, h)
            if data:
                GLib.idle_add(self._deliver_still, gen, data, w, h)

    def _deliver_still(self, gen, data, w, h):
        if gen == self._still_gen and not self.playing and self.on_frame:
            self.on_frame(_texture(data, w, h))
        return False


def _texture(data: bytes, w: int, h: int) -> Gdk.Texture:
    return Gdk.MemoryTexture.new(w, h, Gdk.MemoryFormat.R8G8B8, GLib.Bytes.new(data), w * 3)
