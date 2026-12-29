"""The clip editor: preview, waveform timeline, in/out points, transcript and export."""

from __future__ import annotations

import bisect
import hashlib
import os
import threading
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

from .. import feeds, media, transcript  # noqa: E402
from ..clipper import FRAMINGS, PRESETS, ClipError, ClipJob, Exporter, available_presets, default_output_path  # noqa: E402
from ..player import Player  # noqa: E402
from ..transcript import Segment  # noqa: E402
from ..util import CACHE_DIR, format_duration, format_time, lower_thread_priority, parse_time  # noqa: E402
from .batch import resumable_transcription  # noqa: E402
from .common import run_async, icon_button, open_path, show_in_folder  # noqa: E402
from .timeline import Timeline  # noqa: E402

NUDGE = 0.1


class EditorPage(Gtk.Box):
    def __init__(self, win):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.win = win
        self.lib = win.lib
        self.settings = win.settings
        self.episode: dict | None = None
        self.info: media.MediaInfo | None = None
        self.segments: list[Segment] = []
        self.seg_rows: list[Gtk.ListBoxRow] = []
        self.seg_starts: list[float] = []
        self.current_seg = -1
        self.visible_segs: set[int] | None = None
        self.in_t: float | None = None
        self.out_t: float | None = None
        self.current_clip_id: int | None = None
        self.exporter: Exporter | None = None
        self.wave_cancel: threading.Event | None = None
        self.stt_cancel: threading.Event | None = None
        self._stt_saver = None                  # (episode id, ProgressSaver) while transcribing
        self.cover_path = ""
        self._suppress_entry = False
        self.presets = available_presets()

        self.player = Player(on_position=self._on_position, on_frame=self._on_frame,
                             on_state=self._on_state, on_error=lambda m: self.win.toast(f"Playback error: {m}"))
        self.player.set_volume(float(self.settings["volume"]))

        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, vexpand=True)
        self.append(self.stack)
        empty = Adw.StatusPage(icon_name="media-playlist-shuffle-symbolic", title="Nothing open",
                               description="Open an episode from your library, or open any audio/video file to "
                                           "start clipping.")
        open_btn = Gtk.Button(label="Open a File…", halign=Gtk.Align.CENTER, action_name="win.open-file")
        open_btn.add_css_class("pill")
        open_btn.add_css_class("suggested-action")
        empty.set_child(open_btn)
        self.stack.add_named(empty, "empty")
        self.stack.add_named(self._build_editor(), "editor")
        self._install_actions()

    # ================================================================== building
    def _build_editor(self) -> Gtk.Widget:
        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL, wide_handle=True,
                          resize_end_child=False, shrink_end_child=False, shrink_start_child=False)
        main = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin_top=12, margin_bottom=12,
                       margin_start=14, margin_end=10)
        paned.set_start_child(main)

        head = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.title_label = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END, css_classes=["title-3"])
        self.subtitle_label = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END, css_classes=["dim-label"])
        head.append(self.title_label)
        head.append(self.subtitle_label)
        main.append(head)

        # preview area
        overlay = Gtk.Overlay(vexpand=True, css_classes=["video-area"], overflow=Gtk.Overflow.HIDDEN)
        overlay.set_size_request(-1, 150)
        self.picture = Gtk.Picture(content_fit=Gtk.ContentFit.CONTAIN, can_shrink=True, hexpand=True, vexpand=True)
        overlay.set_child(self.picture)
        self.placeholder = Gtk.Image(icon_name="audio-x-generic-symbolic", pixel_size=96, opacity=0.5,
                                     halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        overlay.add_overlay(self.placeholder)
        click = Gtk.GestureClick()
        click.connect("released", lambda *_: self.player.toggle())
        overlay.add_controller(click)
        main.append(overlay)

        self.timeline = Timeline(self._on_timeline_seek, self._on_timeline_range)
        main.append(self.timeline)

        # transport
        transport = Gtk.Box(spacing=6)
        transport.append(icon_button("go-first-symbolic", "Jump to clip start  [", self.jump_in))
        transport.append(icon_button("media-seek-backward-symbolic", "Back 5 seconds  Shift+←",
                                     lambda *_: self.seek_rel(-5)))
        self.play_btn = icon_button("media-playback-start-symbolic", "Play / pause  Space",
                                    lambda *_: self.player.toggle())
        self.play_btn.add_css_class("circular")
        self.play_btn.add_css_class("suggested-action")
        self.play_btn.add_css_class("big-play")
        transport.append(self.play_btn)
        transport.append(icon_button("media-seek-forward-symbolic", "Forward 5 seconds  Shift+→",
                                     lambda *_: self.seek_rel(5)))
        transport.append(icon_button("go-last-symbolic", "Jump to clip end  ]", self.jump_out))
        self.time_label = Gtk.Label(label="0:00.0 / 0:00", css_classes=["timecode"], margin_start=8)
        transport.append(self.time_label)
        transport.append(Gtk.Box(hexpand=True))
        transport.append(icon_button("zoom-out-symbolic", "Zoom out  −", lambda *_: self.timeline.zoom(1.6)))
        transport.append(icon_button("zoom-fit-best-symbolic", "Show whole episode  0",
                                     lambda *_: self.timeline.zoom_fit()))
        transport.append(icon_button("zoom-in-symbolic", "Zoom in  +", lambda *_: self.timeline.zoom(1 / 1.6)))
        vol_icon = Gtk.Image(icon_name="audio-volume-high-symbolic", margin_start=8)
        transport.append(vol_icon)
        self.volume = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 1.5, 0.05)
        self.volume.set_size_request(90, -1)
        self.volume.set_value(float(self.settings["volume"]))
        self.volume.connect("value-changed", self._on_volume)
        transport.append(self.volume)
        main.append(transport)

        # clip range
        rng = Gtk.Box(spacing=6, css_classes=["card", "range-card"])
        rng.append(Gtk.Label(label="IN", css_classes=["caption-heading", "accent"], margin_start=4))
        self.in_entry = self._time_entry("in")
        rng.append(self.in_entry)
        rng.append(icon_button("list-add-symbolic", "Set IN at playhead  I", lambda *_: self.set_in_here(),
                               css="flat"))
        rng.append(self._nudge_box("in"))
        rng.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL, margin_start=4, margin_end=4))
        rng.append(Gtk.Label(label="OUT", css_classes=["caption-heading", "accent"]))
        self.out_entry = self._time_entry("out")
        rng.append(self.out_entry)
        rng.append(icon_button("list-add-symbolic", "Set OUT at playhead  O", lambda *_: self.set_out_here(),
                               css="flat"))
        rng.append(self._nudge_box("out"))
        self.length_label = Gtk.Label(label="", css_classes=["dim-label", "timecode"], hexpand=True, xalign=0.5)
        rng.append(self.length_label)
        self.preview_btn = Gtk.Button(label="Preview", tooltip_text="Play just the clip  P")
        self.preview_btn.set_child(_label_icon("media-playback-start-symbolic", "Preview"))
        self.preview_btn.connect("clicked", lambda *_: self.preview())
        rng.append(self.preview_btn)
        self.clear_btn = icon_button("edit-clear-symbolic", "Clear the selection  Esc", lambda *_: self.clear_range(),
                                     css="flat")
        rng.append(self.clear_btn)
        main.append(rng)

        main.append(self._build_export_card())

        # sidebar
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["editor-sidebar"])
        side.set_size_request(340, -1)
        self.side_stack = Gtk.Stack(vexpand=True)
        switcher = Gtk.StackSwitcher(stack=self.side_stack, halign=Gtk.Align.CENTER, margin_top=8, margin_bottom=6)
        side.append(switcher)
        side.append(self.side_stack)
        self.side_stack.add_titled(self._build_transcript_panel(), "transcript", "Transcript")
        self.side_stack.add_titled(self._build_clips_panel(), "clips", "Saved Clips")
        paned.set_end_child(side)
        paned.set_position(860)
        self._update_range_ui()
        return paned

    def _time_entry(self, which: str) -> Gtk.Entry:
        e = Gtk.Entry(width_chars=10, max_width_chars=11, css_classes=["timecode"], placeholder_text="0:00.000")
        e.set_tooltip_text("Type a time like 12:34.5, 1:02:03 or 754s and press Enter")
        e.connect("activate", lambda *_: self._entry_commit(which))
        focus = Gtk.EventControllerFocus()
        focus.connect("leave", lambda *_: self._entry_commit(which))
        e.add_controller(focus)
        return e

    def _nudge_box(self, which: str) -> Gtk.Widget:
        box = Gtk.Box(css_classes=["linked"])
        box.append(icon_button("pan-start-symbolic", f"Move {which.upper()} back {NUDGE}s",
                               lambda *_: self.nudge(which, -NUDGE)))
        box.append(icon_button("pan-end-symbolic", f"Move {which.upper()} forward {NUDGE}s",
                               lambda *_: self.nudge(which, NUDGE)))
        return box

    def _build_export_card(self) -> Gtk.Widget:
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, css_classes=["card", "export-card"])
        grid = Gtk.Grid(column_spacing=10, row_spacing=8)
        card.append(grid)
        grid.attach(Gtk.Label(label="Title", xalign=1, css_classes=["dim-label"]), 0, 0, 1, 1)
        self.title_entry = Gtk.Entry(hexpand=True, placeholder_text="Headline shown on the clip and used as the filename")
        grid.attach(self.title_entry, 1, 0, 3, 1)

        grid.attach(Gtk.Label(label="Format", xalign=1, css_classes=["dim-label"]), 0, 1, 1, 1)
        self.preset_dd = Gtk.DropDown.new_from_strings([p.label for p in self.presets])
        self.preset_dd.set_hexpand(True)
        keys = [p.key for p in self.presets]
        self.preset_dd.set_selected(keys.index(self.settings["preset"]) if self.settings["preset"] in keys else 0)
        self.preset_dd.connect("notify::selected", self._on_preset_changed)
        grid.attach(self.preset_dd, 1, 1, 1, 1)
        grid.attach(Gtk.Label(label="Framing", xalign=1, css_classes=["dim-label"]), 2, 1, 1, 1)
        self.framing_keys = list(FRAMINGS)
        self.framing_dd = Gtk.DropDown.new_from_strings(list(FRAMINGS.values()))
        fr = self.settings["framing"]
        self.framing_dd.set_selected(self.framing_keys.index(fr) if fr in self.framing_keys else 0)
        self.framing_dd.connect("notify::selected", lambda *_: self._remember())
        grid.attach(self.framing_dd, 3, 1, 1, 1)

        opts = Gtk.Box(spacing=14)
        self.opt_title = Gtk.CheckButton(label="Title on video", active=bool(self.settings["title_overlay"]))
        self.opt_captions = Gtk.CheckButton(label="Burn in captions", active=bool(self.settings["captions"]))
        self.opt_normalize = Gtk.CheckButton(label="Normalize loudness", active=bool(self.settings["normalize"]))
        self.opt_fade = Gtk.CheckButton(label="Fade in/out", active=float(self.settings["fade"]) > 0)
        self.opt_normalize.set_tooltip_text("Even out the volume to the -16 LUFS level used by podcast and social apps")
        for w in (self.opt_title, self.opt_captions, self.opt_normalize, self.opt_fade):
            w.connect("toggled", lambda *_: self._remember())
            opts.append(w)
        grid.attach(Gtk.Label(label="Options", xalign=1, css_classes=["dim-label"]), 0, 2, 1, 1)
        grid.attach(opts, 1, 2, 3, 1)

        actions = Gtk.Box(spacing=8)
        self.save_btn = Gtk.Button(label="Save Marker", tooltip_text="Remember this clip to export later  Ctrl+S")
        self.save_btn.connect("clicked", lambda *_: self.save_marker())
        actions.append(self.save_btn)
        self.export_progress = Gtk.ProgressBar(show_text=True, hexpand=True, valign=Gtk.Align.CENTER, visible=False)
        actions.append(self.export_progress)
        spacer = Gtk.Box(hexpand=True)
        actions.append(spacer)
        self._export_spacer = spacer
        self.cancel_btn = Gtk.Button(label="Cancel", visible=False)
        self.cancel_btn.connect("clicked", lambda *_: self.exporter and self.exporter.cancel())
        actions.append(self.cancel_btn)
        self.export_btn = Gtk.Button(css_classes=["suggested-action"], tooltip_text="Render the clip  Ctrl+E")
        self.export_btn.set_child(_label_icon("document-save-symbolic", "Export Clip"))
        self.export_btn.connect("clicked", lambda *_: self.export())
        actions.append(self.export_btn)
        card.append(actions)
        self._on_preset_changed()
        return card

    def _build_transcript_panel(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        bar = Gtk.Box(spacing=6, margin_start=8, margin_end=8, margin_bottom=6)
        self.search = Gtk.SearchEntry(placeholder_text="Find a quote…", hexpand=True)
        self.search.connect("search-changed", self._on_search_changed)
        self.search.connect("activate", self._on_search_activate)
        bar.append(self.search)
        self.follow_btn = Gtk.ToggleButton(icon_name="find-location-symbolic", active=True,
                                           tooltip_text="Follow playback")
        bar.append(self.follow_btn)
        menu = Gio.Menu()
        menu.append("Import Transcript File…", "editor.import-transcript")
        menu.append("Fetch Transcript from Feed", "editor.fetch-transcript")
        menu.append("Transcribe with Whisper…", "editor.transcribe")
        menu.append("Remove Transcript", "editor.clear-transcript")
        bar.append(Gtk.MenuButton(icon_name="view-more-symbolic", menu_model=menu, tooltip_text="Transcript"))
        box.append(bar)

        self.tstack = Gtk.Stack(vexpand=True)
        box.append(self.tstack)
        status = Adw.StatusPage(icon_name="format-justify-left-symbolic", title="No Transcript",
                                description="A transcript lets you search for what was said, jump straight to it "
                                            "and add captions to your clips.")
        status.add_css_class("compact")
        btns = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, halign=Gtk.Align.CENTER)
        self.fetch_btn = Gtk.Button(label="Fetch from Podcast Feed", action_name="editor.fetch-transcript",
                                    css_classes=["pill", "suggested-action"])
        btns.append(self.fetch_btn)
        btns.append(Gtk.Button(label="Import SRT / VTT / JSON…", action_name="editor.import-transcript",
                               css_classes=["pill"]))
        self.transcribe_btn = Gtk.Button(label="Transcribe Automatically", action_name="editor.transcribe",
                                         css_classes=["pill"])
        btns.append(self.transcribe_btn)
        status.set_child(btns)
        self.tstack.add_named(status, "empty")

        scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)
        self.tlist = Gtk.ListBox(selection_mode=Gtk.SelectionMode.MULTIPLE, css_classes=["transcript-list"])
        self.tlist.set_activate_on_single_click(True)
        self.tlist.connect("row-activated", self._on_segment_activated)
        self.tlist.connect("selected-rows-changed", self._on_segments_selected)
        self.tlist.set_filter_func(self._segment_filter)
        scroller.set_child(self.tlist)
        self.tscroll = scroller
        self.tstack.add_named(scroller, "list")

        working = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, valign=Gtk.Align.CENTER,
                          margin_start=24, margin_end=24)
        working.append(Adw.Spinner(height_request=32))
        self.work_label = Gtk.Label(label="Working…", wrap=True, justify=Gtk.Justification.CENTER)
        working.append(self.work_label)
        self.work_progress = Gtk.ProgressBar()
        working.append(self.work_progress)
        self.work_cancel = Gtk.Button(label="Cancel", halign=Gtk.Align.CENTER)
        self.work_cancel.connect("clicked", lambda *_: self.stt_cancel and self.stt_cancel.set())
        working.append(self.work_cancel)
        self.tstack.add_named(working, "working")

        self.lines_revealer = Gtk.Revealer(transition_type=Gtk.RevealerTransitionType.SLIDE_UP)
        lines_btn = Gtk.Button(css_classes=["suggested-action"], margin_start=8, margin_end=8, margin_top=6,
                               margin_bottom=8, tooltip_text="Set IN/OUT to the selected lines  Enter")
        self.lines_btn_label = _label_icon("edit-cut-symbolic", "Clip Selected Line")
        lines_btn.set_child(self.lines_btn_label)
        lines_btn.connect("clicked", lambda *_: self.clip_selected_lines())
        self.lines_revealer.set_child(lines_btn)
        box.append(self.lines_revealer)
        return box

    def _build_clips_panel(self) -> Gtk.Widget:
        self.clips_stack = Gtk.Stack()
        empty = Adw.StatusPage(icon_name="edit-cut-symbolic", title="No Clips Yet",
                               description="Mark a moment with I and O (or drag on the waveform), then use "
                                           "Save Marker or Export Clip.")
        empty.add_css_class("compact")
        self.clips_stack.add_named(empty, "empty")
        scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)
        self.clips_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"],
                                      margin_start=8, margin_end=8, margin_top=4, margin_bottom=8,
                                      valign=Gtk.Align.START)
        scroller.set_child(self.clips_list)
        self.clips_stack.add_named(scroller, "list")
        return self.clips_stack

    def _install_actions(self):
        group = Gio.SimpleActionGroup()
        self.actions = {}
        for name, cb in [("import-transcript", self.import_transcript), ("fetch-transcript", self.fetch_transcript),
                         ("transcribe", self.transcribe), ("clear-transcript", self.clear_transcript)]:
            act = Gio.SimpleAction.new(name, None)
            act.connect("activate", lambda *_a, f=cb: f())
            group.add_action(act)
            self.actions[name] = act
        self.insert_action_group("editor", group)
        self._update_transcript_actions()

    # ================================================================== loading
    def load_episode(self, ep: dict, at: float | None = None, rng: tuple[float, float] | None = None,
                     clip: dict | None = None) -> bool:
        path = ep.get("file_path") or ""
        same = self.episode is not None and self.episode["id"] == ep["id"] and self.info is not None
        if not same:
            try:
                info = media.probe(path)
            except media.MediaError as e:
                self.win.toast(f"Can't open this file: {e}")
                return False
            if self.wave_cancel:
                self.wave_cancel.set()
            self.episode, self.info = ep, info
            if abs((ep.get("duration") or 0) - info.duration) > 1 or bool(ep.get("has_video")) != info.has_video:
                self.lib.update_episode(ep["id"], duration=info.duration, has_video=int(info.has_video))
            self.player.load(path, info)
            self.timeline.reset(info.duration)
            self.title_label.set_text(ep["title"])
            bits = [ep.get("show_title") or "", format_duration(info.duration),
                    f"{info.width}×{info.height} video" if info.has_video else "audio"]
            self.subtitle_label.set_text("  ·  ".join(b for b in bits if b))
            self.picture.set_paintable(None)
            self.placeholder.set_visible(not info.has_video)
            self.current_clip_id = None
            self.title_entry.set_text("")
            self.search.set_text("")
            self._set_range(None, None)
            self._load_cover()
            self._start_waveform()
            self._load_transcript()
            self._reload_clips()
            self._on_preset_changed()
            self.stack.set_visible_child_name("editor")
        if clip:
            self.load_clip(clip)
        elif rng:
            self._set_range(*rng)
            self.timeline.zoom_to(*rng)
            self.player.seek(rng[0])
        elif at is not None:
            self.player.seek(at)
        return True

    def reload_episode_record(self):
        if self.episode:
            fresh = self.lib.get_episode(self.episode["id"])
            if fresh:
                self.episode = fresh
            self._update_transcript_actions()

    def close_episode(self):
        self.player.unload()
        if self.wave_cancel:
            self.wave_cancel.set()
        self.episode = self.info = None
        self.stack.set_visible_child_name("empty")

    def _start_waveform(self):
        info, path = self.info, self.episode["file_path"]
        if not info.has_audio:
            self.timeline.set_peaks(None)
            return
        cancel = threading.Event()
        self.wave_cancel = cancel
        episode_id = self.episode["id"]

        def progress(f):
            GLib.idle_add(lambda: (not cancel.is_set() and self.timeline.set_loading(f), False)[1])

        def done(peaks):
            if not cancel.is_set() and self.episode and self.episode["id"] == episode_id:
                self.timeline.set_peaks(peaks)

        run_async(media.compute_waveform, path, progress, cancel, info.duration, on_done=done,
                  on_error=lambda e: None if cancel.is_set() else self.timeline.set_peaks(None))

    def _load_cover(self):
        self.cover_path = ""
        if self.info.has_video:
            return
        path = self.episode["file_path"]
        image_url = self.episode.get("show_image_url") or ""
        episode_id = self.episode["id"]

        def work():
            img_dir = CACHE_DIR / "images"
            img_dir.mkdir(parents=True, exist_ok=True)
            if self.info.has_cover:
                target = img_dir / f"{media.file_key(path)}.png"
                if not target.exists():
                    data = media.extract_cover(path)
                    if data:
                        target.write_bytes(data)
                if target.exists():
                    return str(target)
            if image_url:
                target = img_dir / (hashlib.sha1(image_url.encode()).hexdigest() + ".img")
                if not target.exists():
                    target.write_bytes(feeds.fetch_bytes(image_url, max_bytes=15 * 1024 * 1024))
                return str(target)
            return ""

        def done(p):
            if not p or not self.episode or self.episode["id"] != episode_id:
                return
            try:
                tex = Gdk.Texture.new_from_filename(p)
            except GLib.Error:
                return
            self.cover_path = p
            self.picture.set_paintable(tex)
            self.placeholder.set_visible(False)

        run_async(work, on_done=done, on_error=lambda e: None)

    # ================================================================== player callbacks
    def _on_position(self, t: float):
        dur = self.info.duration if self.info else 0
        self.time_label.set_text(f"{format_time(t, 1)} / {format_time(dur, 0)}")
        self.timeline.follow = self.player.playing
        self.timeline.set_position(t)
        self._highlight_segment(t)

    def _on_frame(self, texture):
        self.picture.set_paintable(texture)

    def _on_state(self, playing: bool):
        self.play_btn.set_icon_name("media-playback-pause-symbolic" if playing else "media-playback-start-symbolic")

    def _on_volume(self, scale):
        self.player.set_volume(scale.get_value())
        self.settings["volume"] = round(scale.get_value(), 2)

    # ================================================================== range editing
    def _on_timeline_seek(self, t):
        self.player.seek(t)

    def _on_timeline_range(self, a, b):
        self._set_range(a, b, from_timeline=True)

    def _set_range(self, a, b, from_timeline=False):
        dur = self.info.duration if self.info else 0
        if a is not None:
            a = max(0.0, min(a, dur))
        if b is not None:
            b = max(0.0, min(b, dur))
        if a is not None and b is not None and b < a:
            a, b = b, a
        self.in_t, self.out_t = a, b
        if not from_timeline:
            self.timeline.set_range(a, b)
        self._update_range_ui()

    def _update_range_ui(self):
        self._suppress_entry = True
        self.in_entry.set_text(format_time(self.in_t, 3) if self.in_t is not None else "")
        self.out_entry.set_text(format_time(self.out_t, 3) if self.out_t is not None else "")
        for e in (self.in_entry, self.out_entry):
            e.remove_css_class("error")
        self._suppress_entry = False
        complete = self.in_t is not None and self.out_t is not None and self.out_t - self.in_t > 0.05
        if complete:
            length = self.out_t - self.in_t
            self.length_label.set_text(f"Length {format_time(length, 1)}")
            self.length_label.set_tooltip_text("Most social platforms favour clips under 60 seconds"
                                               if length > 60 else None)
        else:
            self.length_label.set_text("Mark IN and OUT" if self.info else "")
        for w in (self.preview_btn, self.export_btn, self.save_btn):
            w.set_sensitive(complete and self.exporter is None if w is not self.preview_btn else complete)
        self.clear_btn.set_sensitive(self.in_t is not None or self.out_t is not None)

    def _entry_commit(self, which):
        if self._suppress_entry or not self.info:
            return
        entry = self.in_entry if which == "in" else self.out_entry
        text = entry.get_text().strip()
        if not text:
            if which == "in":
                self._set_range(None, self.out_t)
            else:
                self._set_range(self.in_t, None)
            return
        try:
            t = parse_time(text)
        except ValueError:
            entry.add_css_class("error")
            return
        if which == "in":
            self._set_range(t, self.out_t)
        else:
            self._set_range(self.in_t, t)
        self.player.seek(t)

    def set_in_here(self):
        if not self.info:
            return
        t = self.player.position
        out = self.out_t if self.out_t is not None and self.out_t > t else None
        self._set_range(t, out)

    def set_out_here(self):
        if not self.info:
            return
        t = self.player.position
        a = self.in_t if self.in_t is not None and self.in_t < t else None
        self._set_range(a, t)
        if self.player.playing and a is not None:
            self.player.pause()

    def nudge(self, which, delta):
        if which == "in" and self.in_t is not None:
            self._set_range(self.in_t + delta, self.out_t)
            self.player.seek(self.in_t)
        elif which == "out" and self.out_t is not None:
            self._set_range(self.in_t, self.out_t + delta)
            self.player.seek(max(self.out_t - 2.0, self.in_t or 0) if self.player.playing else self.out_t)

    def clear_range(self):
        self.current_clip_id = None
        self._set_range(None, None)

    def preview(self):
        if self.in_t is not None and self.out_t is not None:
            self.player.play(self.in_t, stop_at=self.out_t)

    def jump_in(self, *_):
        if self.in_t is not None:
            self.player.seek(self.in_t)

    def jump_out(self, *_):
        if self.out_t is not None:
            self.player.seek(self.out_t)

    def seek_rel(self, delta):
        if self.info:
            self.player.seek(self.player.position + delta)

    # ================================================================== keyboard
    def handle_key(self, keyval, state) -> bool:
        if not self.info or self.stack.get_visible_child_name() != "editor":
            return False
        ctrl = bool(state & Gdk.ModifierType.CONTROL_MASK)
        shift = bool(state & Gdk.ModifierType.SHIFT_MASK)
        alt = bool(state & Gdk.ModifierType.ALT_MASK)
        k = Gdk.keyval_name(keyval) or ""
        if ctrl and k in ("e", "E"):
            self.export()
            return True
        if ctrl and k in ("s", "S"):
            self.save_marker()
            return True
        if ctrl and k in ("f", "F"):
            self.side_stack.set_visible_child_name("transcript")
            self.search.grab_focus()
            return True
        if ctrl or alt:
            return False
        step = 5.0 if shift else 1.0
        handlers = {
            "space": self.player.toggle,
            "k": self.player.toggle,
            "i": self.set_in_here, "I": self.set_in_here,
            "o": self.set_out_here, "O": self.set_out_here,
            "p": self.preview, "P": self.preview,
            "bracketleft": self.jump_in, "bracketright": self.jump_out,
            "Left": lambda: self.seek_rel(-step), "Right": lambda: self.seek_rel(step),
            "j": lambda: self.seek_rel(-5), "l": lambda: self.seek_rel(5),
            "comma": lambda: self.seek_rel(-0.1), "period": lambda: self.seek_rel(0.1),
            "Home": lambda: self.player.seek(0), "End": lambda: self.player.seek(self.info.duration),
            "plus": lambda: self.timeline.zoom(1 / 1.6), "equal": lambda: self.timeline.zoom(1 / 1.6),
            "KP_Add": lambda: self.timeline.zoom(1 / 1.6),
            "minus": lambda: self.timeline.zoom(1.6), "KP_Subtract": lambda: self.timeline.zoom(1.6),
            "0": self.timeline.zoom_fit,
            "Escape": self.clear_range,
        }
        if k == "Return" and self.lines_revealer.get_reveal_child():
            self.clip_selected_lines()
            return True
        fn = handlers.get(k)
        if fn:
            fn()
            return True
        return False

    # ================================================================== transcript
    def _load_transcript(self):
        rows = self.lib.get_segments(self.episode["id"]) if self.episode else []
        self.segments = transcript.segments_from_rows(rows)
        self._render_transcript()

    def _render_transcript(self):
        self.tlist.unselect_all()
        self.tlist.remove_all()
        self.seg_rows = []
        self.seg_starts = [s.start for s in self.segments]
        self.current_seg = -1
        self.visible_segs = None
        for s in self.segments:
            row = Gtk.ListBoxRow(css_classes=["transcript-row"])
            box = Gtk.Box(spacing=10, margin_top=6, margin_bottom=6, margin_start=10, margin_end=10)
            box.append(Gtk.Label(label=format_time(s.start, 0), css_classes=["transcript-time"], valign=Gtk.Align.START,
                                 width_chars=7, xalign=0))
            text = GLib.markup_escape_text(s.text)
            if s.speaker:
                text = f"<b>{GLib.markup_escape_text(s.speaker)}:</b> {text}"
            box.append(Gtk.Label(label=text, use_markup=True, wrap=True, xalign=0, hexpand=True,
                                 wrap_mode=Pango.WrapMode.WORD_CHAR, natural_wrap_mode=Gtk.NaturalWrapMode.WORD))
            row.set_child(box)
            self.tlist.append(row)
            self.seg_rows.append(row)
        self.tstack.set_visible_child_name("list" if self.segments else "empty")
        self.lines_revealer.set_reveal_child(False)
        self._update_transcript_actions()
        self._on_preset_changed()

    def _update_transcript_actions(self):
        if not hasattr(self, "actions"):
            return
        has_ep = self.episode is not None
        has_url = bool(has_ep and self.episode.get("transcript_url"))
        backends = transcript.available_backends()
        self.actions["import-transcript"].set_enabled(has_ep)
        self.actions["fetch-transcript"].set_enabled(has_url)
        self.actions["transcribe"].set_enabled(has_ep)
        self.actions["clear-transcript"].set_enabled(has_ep and bool(self.segments))
        self.fetch_btn.set_visible(has_url)
        self.transcribe_btn.set_tooltip_text(
            "Uses " + ", ".join(backends.values()) if backends else
            "No speech-to-text engine installed yet. Click for instructions.")

    def _highlight_segment(self, t):
        if not self.seg_rows:
            return
        i = bisect.bisect_right(self.seg_starts, t) - 1
        if i >= 0 and t > self.segments[i].end + 2.0:
            i = -1
        if i == self.current_seg:
            return
        if 0 <= self.current_seg < len(self.seg_rows):
            self.seg_rows[self.current_seg].remove_css_class("current")
        self.current_seg = i
        if i >= 0:
            row = self.seg_rows[i]
            row.add_css_class("current")
            if self.player.playing and self.follow_btn.get_active() and self.visible_segs is None:
                self._scroll_to_row(row)

    def _scroll_to_row(self, row):
        ok, bounds = row.compute_bounds(self.tlist)
        if not ok:
            return
        adj = self.tscroll.get_vadjustment()
        y, h = bounds.get_y(), bounds.get_height()
        top, page = adj.get_value(), adj.get_page_size()
        if y < top + 20 or y + h > top + page - 40:
            adj.set_value(max(0, y - page / 3))

    def _on_segment_activated(self, _lb, row):
        i = row.get_index()
        if 0 <= i < len(self.segments):
            self.player.seek(self.segments[i].start)

    def _selected_indices(self) -> list[int]:
        n = len(self.segments)
        return sorted(i for i in (r.get_index() for r in self.tlist.get_selected_rows()) if 0 <= i < n)

    def _on_segments_selected(self, *_):
        idx = self._selected_indices()
        self.lines_revealer.set_reveal_child(bool(idx))
        if idx:
            n = idx[-1] - idx[0] + 1
            a, b = self.segments[idx[0]].start, self.segments[idx[-1]].end
            label = f"Clip {'Selected Line' if n == 1 else f'{n} Lines'} ({format_time(b - a, 0)})"
            self.lines_btn_label.get_last_child().set_text(label)

    def clip_selected_lines(self):
        idx = self._selected_indices()
        if not idx:
            return
        a = self.segments[idx[0]].start - float(self.settings["pad_before"])
        b = self.segments[idx[-1]].end + float(self.settings["pad_after"])
        self.current_clip_id = None
        self._set_range(a, b)
        self.timeline.zoom_to(self.in_t, self.out_t)
        self.player.seek(self.in_t)

    def _segment_filter(self, row):
        return self.visible_segs is None or row.get_index() in self.visible_segs

    def _on_search_changed(self, entry):
        q = entry.get_text().strip()
        if not q:
            self.visible_segs = None
        else:
            hits = transcript.find_quote(self.segments, q)
            self.visible_segs = {i for a, b in hits for i in range(a, b + 1)}
        self.tlist.invalidate_filter()
        if self.visible_segs is None and 0 <= self.current_seg < len(self.seg_rows):
            GLib.idle_add(lambda: (self._scroll_to_row(self.seg_rows[self.current_seg]), False)[1])

    def _on_search_activate(self, entry):
        hits = transcript.find_quote(self.segments, entry.get_text())
        if not hits:
            return
        a, b = hits[0]
        self.tlist.unselect_all()
        for i in range(a, b + 1):
            self.tlist.select_row(self.seg_rows[i])
        self.player.seek(self.segments[a].start)

    def import_transcript(self):
        if not self.episode:
            return
        dialog = Gtk.FileDialog(title="Import Transcript")
        filters = Gio.ListStore.new(Gtk.FileFilter)
        f = Gtk.FileFilter(name="Transcripts (SRT, VTT, JSON)")
        for pat in ("*.srt", "*.vtt", "*.json", "*.SRT", "*.VTT"):
            f.add_pattern(pat)
        filters.append(f)
        dialog.set_filters(filters)
        episode_id = self.episode["id"]

        def chosen(dlg, res):
            try:
                gfile = dlg.open_finish(res)
            except GLib.Error:
                return
            path = gfile.get_path()
            try:
                segs = transcript.parse_transcript(Path(path).read_bytes(), Path(path).suffix)
            except (OSError, transcript.TranscriptError) as e:
                self.win.toast(f"Couldn't read transcript: {e}")
                return
            self._store_transcript(episode_id, segs)

        dialog.open(self.win, None, chosen)

    def fetch_transcript(self):
        if not self.episode or not self.episode.get("transcript_url"):
            return
        ep = self.episode
        self._show_working("Downloading transcript…", cancellable=False)

        def work():
            data = feeds.fetch_bytes(ep["transcript_url"])
            return transcript.parse_transcript(data, ep.get("transcript_type") or ep["transcript_url"])

        run_async(work, on_done=lambda segs: self._store_transcript(ep["id"], segs),
                  on_error=lambda e: (self.win.toast(f"Couldn't fetch transcript: {e}"), self._render_transcript()))

    def transcribe(self):
        if not self.episode:
            return
        if self.win.transcriber.state(self.episode["id"]):
            self.win.toast("Transcribe All is already working on this episode.")
            return
        backends = transcript.available_backends()
        backend = self.settings["whisper_backend"]
        if not backends or (backend != "auto" and backend not in backends):
            self.win.show_transcription_help()
            return
        if backend in ("auto", "whisper.cpp") and list(backends) == ["whisper.cpp"] and \
                not self.settings["whisper_cpp_model"]:
            self.win.toast("whisper.cpp needs a model file — choose one in Preferences.")
            return
        ep, info = self.episode, self.info
        cancel = threading.Event()
        self.stt_cancel = cancel
        self._show_working("Starting the speech-to-text engine…")
        pulsing = {"on": True}

        def pulse():
            if pulsing["on"] and self.stt_cancel is cancel:
                self.work_progress.pulse()
                return True
            return False

        GLib.timeout_add(120, pulse)

        def progress(f):
            def apply():
                was_pulsing = pulsing["on"]
                pulsing["on"] = f is None
                if f is None:
                    if not was_pulsing:
                        GLib.timeout_add(120, pulse)
                else:
                    self.work_progress.set_fraction(f)
                return False
            GLib.idle_add(apply)

        def status(text):
            GLib.idle_add(lambda: (self.stt_cancel is cancel and self.work_label.set_text(text), False)[1])

        def work():
            lower_thread_priority()                     # keep the window quick while all cores work
            resume, saver = resumable_transcription(self.lib, ep, self.settings["whisper_model"])
            self._stt_saver = (ep["id"], saver)
            return transcript.transcribe(ep["file_path"], backend, self.settings["whisper_model"],
                                         self.settings["whisper_cpp_model"], info.duration, progress, cancel,
                                         status, resume=resume, checkpoint=saver)

        def finished():
            pulsing["on"] = False
            if self.stt_cancel is cancel:
                self.stt_cancel = None
                self._stt_saver = None

        def done(segs):
            finished()
            self._store_transcript(ep["id"], segs)

        def failed(e):
            finished()
            self.win.toast(str(e) if isinstance(e, transcript.TranscriptError) else f"Transcription failed: {e}")
            if self.episode and self.episode["id"] == ep["id"]:
                self._render_transcript()

        run_async(work, on_done=done, on_error=failed)

    def save_transcription_progress(self) -> int | None:
        """The window is closing: save how far a running transcription got. Returns its episode id."""
        if self.stt_cancel is None or not self._stt_saver:
            return None
        eid, saver = self._stt_saver
        saver.save()
        self.stt_cancel.set()
        return eid

    def _show_working(self, text, cancellable=True):
        self.work_label.set_text(text)
        self.work_progress.set_fraction(0)
        self.work_cancel.set_visible(cancellable)
        self.tstack.set_visible_child_name("working")

    def _store_transcript(self, episode_id, segs):
        if not segs:
            self.win.toast("The transcript was empty.")
            if self.episode and self.episode["id"] == episode_id:
                self._render_transcript()
            return
        self.lib.set_segments(episode_id, segs)
        self.win.toast(f"Transcript added ({len(segs)} lines).")
        self.win.library_changed()
        if self.episode and self.episode["id"] == episode_id:
            self._load_transcript()

    def clear_transcript(self):
        if not self.episode:
            return
        self.lib.clear_segments(self.episode["id"])
        self._load_transcript()
        self.win.library_changed()

    # ================================================================== export
    def _preset(self):
        i = self.preset_dd.get_selected()
        return self.presets[i] if 0 <= i < len(self.presets) else self.presets[0]

    def _on_preset_changed(self, *_):
        if not hasattr(self, "opt_title"):
            return
        p = self._preset()
        is_video = p.kind == "video"
        self.framing_dd.set_sensitive(is_video and p.size is not None and bool(self.info and self.info.has_video))
        self.opt_title.set_sensitive(is_video)
        self.opt_captions.set_sensitive(is_video and bool(self.segments))
        self.opt_captions.set_tooltip_text(None if self.segments else "Add a transcript to enable captions")
        self.opt_normalize.set_sensitive(p.kind != "copy")
        self.opt_fade.set_sensitive(p.kind != "copy")
        self._remember()

    def _remember(self):
        if not hasattr(self, "opt_fade"):
            return
        s = self.settings
        s.data.update({
            "preset": self._preset().key,
            "framing": self.framing_keys[self.framing_dd.get_selected()],
            "title_overlay": self.opt_title.get_active(),
            "captions": self.opt_captions.get_active(),
            "normalize": self.opt_normalize.get_active(),
        })
        if self.opt_fade.get_active() and not float(s["fade"]):
            s.data["fade"] = 0.25
        elif not self.opt_fade.get_active():
            s.data["fade"] = 0.0
        s.save()

    def _make_job(self) -> ClipJob:
        p = self._preset()
        ep = self.episode
        job = ClipJob(
            source=ep["file_path"], info=self.info, start=self.in_t, end=self.out_t, preset=p.key,
            framing=self.framing_keys[self.framing_dd.get_selected()],
            title=self.title_entry.get_text().strip(), subtitle=ep.get("show_title") or "",
            title_overlay=self.opt_title.get_active(),
            segments=self.segments if self.opt_captions.get_active() else [],
            captions=self.opt_captions.get_active(),
            caption_size=int(self.settings["caption_size"] or 0),
            caption_uppercase=bool(self.settings["caption_uppercase"]),
            normalize=self.opt_normalize.get_active(),
            fade=float(self.settings["fade"] or 0.25) if self.opt_fade.get_active() else 0.0,
            cover_image=self.cover_path, save_srt=bool(self.settings["save_srt"]))
        job.output = str(default_output_path(job, self.settings.clips_dir, ep.get("show_title") or "", ep["title"]))
        return job

    def export(self):
        if self.exporter or not self.episode or self.in_t is None or self.out_t is None:
            return
        if self.out_t - self.in_t <= 0.05:
            return
        job = self._make_job()
        exporter = Exporter(job)
        self.exporter = exporter
        clip_id = self.current_clip_id
        episode_id = self.episode["id"]
        self.export_progress.set_visible(True)
        self._export_spacer.set_visible(False)
        self.export_progress.set_fraction(0)
        self.export_progress.set_text("Rendering… 0%")
        self.cancel_btn.set_visible(True)
        self._update_range_ui()
        self.win.register_exporter(exporter)

        def progress(f):
            GLib.idle_add(lambda: (self.export_progress.set_fraction(f),
                                   self.export_progress.set_text(f"Rendering… {int(f * 100)}%"), False)[2])

        def finish():
            self.exporter = None
            self.win.unregister_exporter(exporter)
            self.export_progress.set_visible(False)
            self._export_spacer.set_visible(True)
            self.cancel_btn.set_visible(False)
            self._update_range_ui()

        def done(output):
            finish()
            fields = dict(title=job.title or Path(output).stem, start=job.start, end=job.end, preset=job.preset,
                          options=job.options(), output_path=output)
            if clip_id and self.lib.get_clip(clip_id):
                self.lib.update_clip(clip_id, **fields)
            else:
                new_id = self.lib.add_clip(episode_id, **fields)
                if self.episode and self.episode["id"] == episode_id and self.in_t == job.start:
                    self.current_clip_id = new_id
            self._reload_clips()
            self.win.clips_changed()
            self.win.toast_file(f"Exported “{Path(output).name}”", output)

        def failed(e):
            finish()
            self.win.toast(str(e) if isinstance(e, ClipError) else f"Export failed: {e}", timeout=8)

        run_async(exporter.run, progress, on_done=done, on_error=failed)

    def save_marker(self):
        if not self.episode or self.in_t is None or self.out_t is None or self.out_t - self.in_t <= 0.05:
            return
        title = self.title_entry.get_text().strip() or f"Clip at {format_time(self.in_t, 0)}"
        p = self._preset()
        if self.current_clip_id and self.lib.get_clip(self.current_clip_id):
            self.lib.update_clip(self.current_clip_id, title=title, start=self.in_t, end=self.out_t, preset=p.key)
            self.win.toast("Marker updated.")
        else:
            self.current_clip_id = self.lib.add_clip(self.episode["id"], title, self.in_t, self.out_t, p.key)
            self.win.toast("Marker saved — find it under Saved Clips.")
        self._reload_clips()
        self.win.clips_changed()

    def load_clip(self, clip: dict):
        self.current_clip_id = clip["id"]
        self.title_entry.set_text(clip.get("title") or "")
        keys = [p.key for p in self.presets]
        if clip.get("preset") in keys:
            self.preset_dd.set_selected(keys.index(clip["preset"]))
        self._set_range(clip["start"], clip["end"])
        self.timeline.zoom_to(clip["start"], clip["end"])
        self.player.seek(clip["start"])

    def _reload_clips(self):
        self.clips_list.remove_all()
        clips = self.lib.list_clips(self.episode["id"]) if self.episode else []
        for c in clips:
            row = Adw.ActionRow(title=GLib.markup_escape_text(c["title"] or "Untitled clip"),
                                subtitle=_clip_subtitle(c), activatable=True)
            row.connect("activated", lambda _r, c=c: self.load_clip(c))
            if c["output_path"] and os.path.exists(c["output_path"]):
                row.add_suffix(icon_button("media-playback-start-symbolic", "Open the exported file",
                                           lambda *_a, p=c["output_path"]: open_path(self.win, p), css="flat"))
                row.add_suffix(icon_button("folder-open-symbolic", "Show in folder",
                                           lambda *_a, p=c["output_path"]: show_in_folder(self.win, p), css="flat"))
            row.add_suffix(icon_button("user-trash-symbolic", "Remove from saved clips (keeps the file)",
                                       lambda *_a, cid=c["id"]: self._delete_clip(cid), css="flat"))
            self.clips_list.append(row)
        self.clips_stack.set_visible_child_name("list" if clips else "empty")
        self.side_stack.get_page(self.clips_stack).set_title(f"Saved Clips ({len(clips)})" if clips else "Saved Clips")

    def _delete_clip(self, clip_id):
        self.lib.delete_clip(clip_id)
        if self.current_clip_id == clip_id:
            self.current_clip_id = None
        self._reload_clips()
        self.win.clips_changed()


def _clip_subtitle(c: dict) -> str:
    preset = PRESETS.get(c.get("preset") or "")
    bits = [f"{format_time(c['start'], 0)}–{format_time(c['end'], 0)} ({format_time(c['end'] - c['start'], 1)})"]
    if preset:
        bits.append(preset.label.split(" ·")[0])
    if not (c.get("output_path") and os.path.exists(c["output_path"])):
        bits.append("not exported")
    return "  ·  ".join(bits)


def _label_icon(icon: str, text: str) -> Gtk.Widget:
    box = Gtk.Box(spacing=6, halign=Gtk.Align.CENTER)
    box.append(Gtk.Image(icon_name=icon))
    box.append(Gtk.Label(label=text))
    return box
