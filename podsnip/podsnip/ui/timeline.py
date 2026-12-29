"""Zoomable waveform timeline with playhead and draggable clip in/out handles."""

from __future__ import annotations

import cairo
import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, Gtk  # noqa: E402

from ..media import WAVEFORM_RATE  # noqa: E402
from ..util import format_time  # noqa: E402

OVERVIEW_H = 26
GAP = 6
RULER_H = 18
HANDLE_GRAB = 7
TICK_STEPS = [0.1, 0.2, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200]
ACCENT = (0.21, 0.52, 0.89)
PLAYHEAD = (0.93, 0.26, 0.22)


class Timeline(Gtk.DrawingArea):
    """Callbacks: on_seek(t), on_range(in_t, out_t)."""

    def __init__(self, on_seek, on_range):
        super().__init__()
        self.on_seek = on_seek
        self.on_range = on_range
        self.set_content_height(150)
        self.set_hexpand(True)
        self.add_css_class("timeline")
        self.duration = 0.0
        self.peaks: bytes | None = None
        self.peak_scale = 1.0
        self.loading: float | None = None
        self.position = 0.0
        self.in_t: float | None = None
        self.out_t: float | None = None
        self.view_start = 0.0
        self.view_len = 1.0
        self.follow = True
        self._pointer_x = 0.0
        self._drag_mode = None
        self._drag_origin = (0.0, 0.0)
        self._drag_moved = False
        self._cache_key = None
        self._cache_surface = None
        self.set_draw_func(self._draw)

        drag = Gtk.GestureDrag()
        drag.connect("drag-begin", self._on_drag_begin)
        drag.connect("drag-update", self._on_drag_update)
        drag.connect("drag-end", self._on_drag_end)
        self.add_controller(drag)
        scroll = Gtk.EventControllerScroll.new(Gtk.EventControllerScrollFlags.BOTH_AXES)
        scroll.connect("scroll", self._on_scroll)
        self.add_controller(scroll)
        motion = Gtk.EventControllerMotion()
        motion.connect("motion", self._on_motion)
        self.add_controller(motion)
        self.set_tooltip_text("Click to seek · drag to select a clip · drag the IN/OUT handles to adjust\n"
                              "Scroll to zoom · Shift+scroll to pan · click the overview strip to jump")

    # ------------------------------------------------------------------ public
    def reset(self, duration: float):
        self.duration = max(duration, 0.0)
        self.peaks = None
        self.loading = 0.0
        self.position = 0.0
        self.in_t = self.out_t = None
        self.view_start, self.view_len = 0.0, max(self.duration, 1.0)
        self._invalidate()

    def set_peaks(self, peaks: bytes | None):
        self.peaks = peaks
        self.loading = None
        if peaks:
            sample = sorted(peaks[:: max(1, len(peaks) // 20000)])
            p98 = sample[int(len(sample) * 0.98)] if sample else 255
            self.peak_scale = 1.0 / max(p98, 8)
        self._invalidate()

    def set_loading(self, fraction: float | None):
        self.loading = fraction
        self._invalidate()

    def set_position(self, t: float):
        self.position = t
        if self.follow and self.view_len < self.duration:
            if t > self.view_start + self.view_len * 0.98 or t < self.view_start:
                self.view_start = self._clamp_start(t - self.view_len * 0.05)
                self._cache_key = None
        self.queue_draw()

    def set_range(self, in_t, out_t):
        self.in_t, self.out_t = in_t, out_t
        self.queue_draw()

    def zoom(self, factor: float, around: float | None = None):
        if self.duration <= 0:
            return
        around = self.position if around is None else around
        min_len = min(2.0, self.duration)
        new_len = max(min_len, min(self.duration, self.view_len * factor))
        rel = (around - self.view_start) / self.view_len if self.view_len else 0.5
        self.view_len = new_len
        self.view_start = self._clamp_start(around - rel * new_len)
        self._invalidate()

    def zoom_fit(self):
        self.view_start, self.view_len = 0.0, max(self.duration, 1.0)
        self._invalidate()

    def zoom_to(self, a: float, b: float):
        if b <= a:
            return
        pad = max((b - a) * 0.15, 0.5)
        self.view_len = max(min(b - a + 2 * pad, self.duration), min(2.0, self.duration))
        self.view_start = self._clamp_start(a - pad)
        self._invalidate()

    # ------------------------------------------------------------------ geometry
    def _clamp_start(self, s: float) -> float:
        return max(0.0, min(s, max(self.duration - self.view_len, 0.0)))

    def _t2x(self, t: float, width: float) -> float:
        return (t - self.view_start) / self.view_len * width if self.view_len else 0.0

    def _x2t(self, x: float, width: float) -> float:
        t = self.view_start + x / max(width, 1) * self.view_len
        return max(0.0, min(t, self.duration))

    def _invalidate(self):
        self._cache_key = None
        self.queue_draw()

    # ------------------------------------------------------------------ input
    def _on_motion(self, _ctrl, x, y):
        self._pointer_x = x
        width = self.get_width()
        if y > OVERVIEW_H + GAP and self._hit_handle(x, width):
            self.set_cursor(Gdk.Cursor.new_from_name("ew-resize"))
        elif y <= OVERVIEW_H:
            self.set_cursor(Gdk.Cursor.new_from_name("pointer"))
        else:
            self.set_cursor(Gdk.Cursor.new_from_name("text"))

    def _hit_handle(self, x: float, width: float) -> str | None:
        best, dist = None, HANDLE_GRAB + 1
        for name, t in (("in", self.in_t), ("out", self.out_t)):
            if t is not None:
                d = abs(self._t2x(t, width) - x)
                if d < dist:
                    best, dist = name, d
        return best

    def _on_drag_begin(self, gesture, x, y):
        if self.duration <= 0:
            return
        width = self.get_width()
        self._drag_origin = (x, y)
        self._drag_moved = False
        if y <= OVERVIEW_H + GAP / 2:
            self._drag_mode = "overview"
            self._center_on(x / max(width, 1) * self.duration)
        else:
            self._drag_mode = self._hit_handle(x, width) or "select"

    def _on_drag_update(self, gesture, dx, dy):
        if not self._drag_mode:
            return
        width = self.get_width()
        x = self._drag_origin[0] + dx
        if abs(dx) > 3:
            self._drag_moved = True
        if self._drag_mode == "overview":
            self._center_on(max(0, min(x, width)) / max(width, 1) * self.duration)
        elif self._drag_mode in ("in", "out"):
            t = self._x2t(x, width)
            if self._drag_mode == "in":
                self.in_t = min(t, self.out_t - 0.05) if self.out_t is not None else t
            else:
                self.out_t = max(t, self.in_t + 0.05) if self.in_t is not None else t
            self.queue_draw()
            self.on_range(self.in_t, self.out_t)
        elif self._drag_mode == "select" and self._drag_moved:
            a = self._x2t(self._drag_origin[0], width)
            b = self._x2t(x, width)
            self.in_t, self.out_t = min(a, b), max(a, b)
            self.queue_draw()
            self.on_range(self.in_t, self.out_t)

    def _on_drag_end(self, gesture, dx, dy):
        mode, self._drag_mode = self._drag_mode, None
        if mode == "select" and not self._drag_moved:
            self.on_seek(self._x2t(self._drag_origin[0], self.get_width()))
        elif mode in ("in", "out") and not self._drag_moved:
            self.on_seek(self.in_t if mode == "in" else self.out_t)

    def _center_on(self, t: float):
        self.view_start = self._clamp_start(t - self.view_len / 2)
        self._invalidate()

    def _on_scroll(self, ctrl, dx, dy):
        if self.duration <= 0:
            return False
        state = ctrl.get_current_event_state()
        width = max(self.get_width(), 1)
        if dx or state & Gdk.ModifierType.SHIFT_MASK:
            amount = dx if dx else dy
            self.view_start = self._clamp_start(self.view_start + amount * self.view_len * 0.1)
            self._invalidate()
        elif dy:
            self.zoom(1.25 ** dy, self._x2t(self._pointer_x, width))
        return True

    # ------------------------------------------------------------------ drawing
    def _ink(self):
        try:
            c = self.get_color()
            return c.red, c.green, c.blue
        except (AttributeError, TypeError):
            return 0.5, 0.5, 0.5

    def _draw(self, _area, cr, width, height):
        ink = self._ink()
        key = (width, height, round(self.view_start, 4), round(self.view_len, 4), id(self.peaks),
               self.loading, ink, self.get_scale_factor())
        if key != self._cache_key or self._cache_surface is None:
            self._cache_surface = self._render_static(width, height, ink)
            self._cache_key = key
        cr.set_source_surface(self._cache_surface, 0, 0)
        cr.paint()
        if self.duration <= 0:
            return
        top = OVERVIEW_H + GAP
        # selection in overview + detail
        if self.in_t is not None and self.out_t is not None:
            ox0 = self.in_t / self.duration * width
            ox1 = self.out_t / self.duration * width
            cr.set_source_rgba(*ACCENT, 0.45)
            cr.rectangle(ox0, 0, max(ox1 - ox0, 1.5), OVERVIEW_H)
            cr.fill()
            x0, x1 = self._t2x(self.in_t, width), self._t2x(self.out_t, width)
            cr.set_source_rgba(*ACCENT, 0.20)
            cr.rectangle(x0, top, x1 - x0, height - top)
            cr.fill()
        for name, t in (("IN", self.in_t), ("OUT", self.out_t)):
            if t is None:
                continue
            x = self._t2x(t, width)
            if -20 <= x <= width + 20:
                cr.set_source_rgba(*ACCENT, 1)
                cr.set_line_width(2)
                cr.move_to(x, top)
                cr.line_to(x, height)
                cr.stroke()
                tw = 26 if name == "IN" else 32
                fx = x if name == "IN" else x - tw
                cr.rectangle(fx, height - 16, tw, 16)
                cr.fill()
                cr.set_source_rgb(1, 1, 1)
                cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
                cr.set_font_size(10)
                cr.move_to(fx + 5, height - 4)
                cr.show_text(name)
        # playhead
        cr.set_source_rgb(*PLAYHEAD)
        px = self.position / self.duration * width
        cr.set_line_width(1.5)
        cr.move_to(px, 0)
        cr.line_to(px, OVERVIEW_H)
        cr.stroke()
        x = self._t2x(self.position, width)
        if 0 <= x <= width:
            cr.set_line_width(2)
            cr.move_to(x, top)
            cr.line_to(x, height)
            cr.stroke()
            cr.move_to(x - 6, top)
            cr.line_to(x + 6, top)
            cr.line_to(x, top + 8)
            cr.close_path()
            cr.fill()

    def _render_static(self, width: int, height: int, ink) -> cairo.ImageSurface:
        scale = self.get_scale_factor() or 1
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, max(1, width * scale), max(1, height * scale))
        surf.set_device_scale(scale, scale)
        cr = cairo.Context(surf)
        top = OVERVIEW_H + GAP
        # backgrounds
        cr.set_source_rgba(*ink, 0.07)
        _round_rect(cr, 0, 0, width, OVERVIEW_H, 5)
        cr.fill()
        cr.set_source_rgba(*ink, 0.045)
        _round_rect(cr, 0, top, width, height - top, 6)
        cr.fill()
        if self.duration <= 0:
            return surf
        peaks = self.peaks
        # overview waveform
        if peaks:
            self._bars(cr, peaks, 0, self.duration, width, 2, OVERVIEW_H - 4, ink, 0.45)
        # viewport marker on the overview
        if self.view_len < self.duration:
            vx = self.view_start / self.duration * width
            vw = max(self.view_len / self.duration * width, 3)
            cr.set_source_rgba(*ink, 0.16)
            cr.rectangle(vx, 0, vw, OVERVIEW_H)
            cr.fill()
            cr.set_source_rgba(*ink, 0.5)
            cr.set_line_width(1)
            cr.rectangle(vx + 0.5, 0.5, vw - 1, OVERVIEW_H - 1)
            cr.stroke()
        # ruler
        step = next((s for s in TICK_STEPS if s / self.view_len * width >= 80), TICK_STEPS[-1])
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(10)
        first = int(self.view_start / step) * step
        t = first
        decimals = 1 if step < 1 else 0
        while t <= self.view_start + self.view_len + step:
            x = self._t2x(t, width)
            if 0 <= x <= width:
                cr.set_source_rgba(*ink, 0.35)
                cr.set_line_width(1)
                cr.move_to(int(x) + 0.5, top)
                cr.line_to(int(x) + 0.5, top + 6)
                cr.stroke()
                cr.set_source_rgba(*ink, 0.13)
                cr.move_to(int(x) + 0.5, top + RULER_H)
                cr.line_to(int(x) + 0.5, height)
                cr.stroke()
                cr.set_source_rgba(*ink, 0.65)
                cr.move_to(x + 3, top + 13)
                cr.show_text(format_time(t, decimals))
            t += step
        # detail waveform
        wave_top = top + RULER_H
        if peaks:
            self._bars(cr, peaks, self.view_start, self.view_len, width, wave_top + 2, height - wave_top - 4, ink, 0.6)
        else:
            cr.set_source_rgba(*ink, 0.6)
            cr.set_font_size(12)
            msg = "Analyzing audio…" if self.loading is not None else "No waveform"
            if self.loading:
                msg = f"Analyzing audio… {int(self.loading * 100)}%"
            cr.move_to(12, wave_top + (height - wave_top) / 2)
            cr.show_text(msg)
        return surf

    def _bars(self, cr, peaks, t0, span, width, y, h, ink, alpha):
        if span <= 0 or h <= 0:
            return
        mid = y + h / 2
        per_px = span / width * WAVEFORM_RATE
        n = len(peaks)
        scale = self.peak_scale * (h / 2)
        cr.set_source_rgba(*ink, alpha)
        start_index = t0 * WAVEFORM_RATE
        for x in range(int(width)):
            i0 = int(start_index + x * per_px)
            if i0 >= n:
                break
            i1 = max(i0 + 1, int(start_index + (x + 1) * per_px))
            amp = min(max(peaks[i0:i1]) * scale, h / 2)
            if amp >= 0.5:
                cr.rectangle(x, mid - amp, 1, amp * 2)
            else:
                cr.rectangle(x, mid - 0.5, 1, 1)
        cr.fill()


def _round_rect(cr, x, y, w, h, r):
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -1.5708, 0)
    cr.arc(x + w - r, y + h - r, r, 0, 1.5708)
    cr.arc(x + r, y + h - r, r, 1.5708, 3.1416)
    cr.arc(x + r, y + r, r, 3.1416, 4.7124)
    cr.close_path()
