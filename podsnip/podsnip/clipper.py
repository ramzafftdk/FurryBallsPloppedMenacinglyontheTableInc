"""Clip export: builds and runs ffmpeg commands for each output preset."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import textwrap
import threading
from dataclasses import dataclass, field
from pathlib import Path

from . import media
from .media import FFMPEG, MediaInfo
from .transcript import Segment, build_ass, build_srt, caption_chunks, default_caption_size
from .util import safe_filename, unique_path


class ClipError(Exception):
    pass


@dataclass(frozen=True)
class Preset:
    key: str
    label: str
    kind: str                      # "video" | "audio" | "copy"
    size: tuple[int, int] | None = None
    ext: str = ".mp4"
    needs_encoder: str = ""


PRESETS: dict[str, Preset] = {p.key: p for p in [
    Preset("vertical", "Vertical 9:16 · Reels, TikTok, Shorts", "video", (1080, 1920)),
    Preset("square", "Square 1:1 · Instagram, X, LinkedIn", "video", (1080, 1080)),
    Preset("landscape", "Landscape 16:9 · YouTube (1080p)", "video", (1920, 1080)),
    Preset("source", "Video, same shape as the source", "video", None),
    Preset("audio_m4a", "Audio only · M4A (AAC)", "audio", None, ".m4a", "aac"),
    Preset("audio_mp3", "Audio only · MP3", "audio", None, ".mp3", "libmp3lame"),
    Preset("audio_wav", "Audio only · WAV (lossless)", "audio", None, ".wav"),
    Preset("copy", "Exact copy, no re-encode (fastest; snaps to keyframes)", "copy", None, ""),
]}

FRAMINGS = {
    "blur": "Fit, blurred background",
    "crop": "Fill frame (crop edges)",
    "pad": "Fit, black bars",
}


def available_presets() -> list[Preset]:
    encoders = media.capabilities()["encoders"]
    out = []
    for p in PRESETS.values():
        if p.needs_encoder and encoders and p.needs_encoder not in encoders:
            continue
        out.append(p)
    return out


@dataclass
class ClipJob:
    source: str
    info: MediaInfo
    start: float
    end: float
    preset: str = "vertical"
    framing: str = "blur"
    title: str = ""
    subtitle: str = ""              # e.g. show name, drawn under the title in audiograms
    title_overlay: bool = True
    segments: list[Segment] = field(default_factory=list)   # transcript; empty = no captions
    captions: bool = True
    caption_size: int = 0
    caption_uppercase: bool = False
    normalize: bool = True
    fade: float = 0.25
    cover_image: str = ""           # used for audio-only sources rendered as video
    output: str = ""
    save_srt: bool = False

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)

    def options(self) -> dict:
        return {"framing": self.framing, "title_overlay": self.title_overlay, "captions": self.captions,
                "normalize": self.normalize, "fade": self.fade, "caption_uppercase": self.caption_uppercase}


def _stamp(t: float) -> str:
    t = int(t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{h}h{m:02d}m{s:02d}s" if h else f"{m}m{s:02d}s"


def default_output_path(job: ClipJob, folder: Path, show_title: str = "", episode_title: str = "") -> Path:
    """'<show> - <clip title>.mp4', or '<show> - <episode> (12m34s).mp4' when the clip has no title."""
    preset = PRESETS[job.preset]
    ext = preset.ext or (Path(job.source).suffix or ".mkv")
    label = job.title.strip() or f"{episode_title.strip() or 'Clip'} ({_stamp(job.start)})"
    name = safe_filename(f"{show_title} - {label}" if show_title else label, 110)
    return unique_path(folder / f"{name}{ext}")


def _even(x: float) -> int:
    return max(2, int(round(x / 2)) * 2)


def _font_file(bold: bool = True) -> str:
    fc = shutil.which("fc-match")
    if fc:
        try:
            out = subprocess.run([fc, "-f", "%{file}", "Sans:bold" if bold else "Sans"],
                                 capture_output=True, text=True, timeout=5).stdout.strip()
            if out and os.path.isfile(out) and "'" not in out and ":" not in out:
                return out
        except (OSError, subprocess.TimeoutExpired):
            pass
    return ""


def _wrap(text: str, width_px: int, font_px: int, max_lines: int = 3) -> str:
    per_line = max(8, int(width_px / (font_px * 0.56)))
    lines = textwrap.wrap(text.strip(), per_line)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1][: per_line - 1].rstrip() + "…"
    return "\n".join(lines)


def _drawtext(textfile: Path, size: int, y: str, boxed: bool, font: str, color: str = "white") -> str:
    font_opt = f"fontfile='{font}'" if font else "font='Sans'"
    style = (f":box=1:boxcolor=black@0.55:boxborderw={max(8, size // 2)}" if boxed
             else ":shadowcolor=black@0.7:shadowx=2:shadowy=2")
    return (f"drawtext=textfile='{textfile}':{font_opt}:fontsize={size}:fontcolor={color}"
            f":line_spacing={size // 4}:text_align=C:x=(w-text_w)/2:y={y}{style}")


def build_command(job: ClipJob, tmpdir: Path) -> list[str]:
    """Return the ffmpeg argument list for this job. Writes helper files (captions, title) into tmpdir."""
    preset = PRESETS[job.preset]
    info = job.info
    dur = job.duration
    if info.duration and job.start >= info.duration - 0.05:
        raise ClipError(f"The start point is past the end of the file ({info.duration:.1f}s long).")
    if dur <= 0.05:
        raise ClipError("The clip is empty: set an end point after the start point.")
    if not job.output:
        raise ClipError("No output file chosen.")

    cmd = [FFMPEG, "-nostdin", "-hide_banner", "-v", "error", "-y", "-progress", "pipe:1", "-nostats",
           "-ss", f"{job.start:.3f}", "-i", job.source]

    if preset.kind == "copy":
        cmd += ["-t", f"{dur:.3f}", "-map", "0:v:0?", "-map", "0:a:0?", "-c", "copy",
                "-avoid_negative_ts", "make_zero", job.output]
        return cmd

    fade = max(0.0, min(job.fade, dur / 3))
    # ---------------------------------------------------------------- audio chain
    afilters = []
    if fade > 0:
        afilters += [f"afade=t=in:st=0:d={fade:.3f}", f"afade=t=out:st={dur - fade:.3f}:d={fade:.3f}"]
    if job.normalize:
        afilters += ["loudnorm=I=-16:TP=-1.5:LRA=11"]
    afilters += ["aresample=48000"]

    if preset.kind == "audio":
        if not info.has_audio:
            raise ClipError("This file has no audio track.")
        cmd += ["-t", f"{dur:.3f}", "-af", ",".join(afilters), "-vn", "-map", "0:a:0"]
        if preset.ext == ".m4a":
            cmd += ["-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"]
        elif preset.ext == ".mp3":
            cmd += ["-c:a", "libmp3lame", "-q:a", "2"]
        else:
            cmd += ["-c:a", "pcm_s16le"]
        cmd += [job.output]
        return cmd

    # ---------------------------------------------------------------- video
    graph: list[str] = []
    audiogram = not info.has_video
    if preset.size:
        W, H = preset.size
    elif audiogram:
        W, H = 1920, 1080
    else:
        W, H = media.fit_size(info.width, info.height, 1920, 1920)
    portrait = H > W
    font = _font_file(bold=True)
    title_y = None                     # where the title block should sit (None = no room / disabled)
    caption_margin = None
    fps = 30 if audiogram else min(round(info.fps or 30), 60)
    want_captions = job.captions and bool(job.segments)
    tsize = _even(min(W, H) * (0.058 if portrait else 0.05))
    title_text = _wrap(job.title, int(W * 0.86), tsize) if job.title_overlay and job.title.strip() else ""
    title_h = (title_text.count("\n") + 1) * int(tsize * 1.45) if title_text else 0
    ssize = _even(tsize * 0.62)
    sub_text = job.subtitle.strip() if (audiogram and title_text) else ""
    sub_y = None
    title_boxed = False

    if audiogram:
        if not info.has_audio:
            raise ClipError("This file has no audio track.")
        cover = job.cover_image if job.cover_image and os.path.isfile(job.cover_image) else ""
        if cover:
            cmd += ["-loop", "1", "-framerate", str(fps), "-i", cover]
        # Lay out top-down: title, show name, cover art, waveform, captions.
        margin = _even(H * 0.05)
        gap = _even(H * 0.03)
        title_y = margin
        y = margin + title_h
        if sub_text:
            sub_y = y + ssize // 3
            y = sub_y + int(ssize * 1.6)
        y += gap
        caption_margin = _even(H * (0.07 if portrait else 0.05))
        bottom = caption_margin + int(default_caption_size(W, H, job.caption_size) * 2.9) if want_captions else margin
        free = max(H - y - bottom, _even(H * 0.3))
        small_w, small_h = _even(W / 4), _even(H / 4)
        if cover:
            wave_h = _even(min(H * 0.1, free * 0.25))
            art = _even(max(min(min(W, H) * 0.62, free - wave_h - gap), H * 0.15))
            art_y = y + max(0, (free - (art + gap + wave_h)) // 2)
            wave_y = art_y + art + gap
            graph.append("[1:v]split=2[c1][c2]")
            graph.append(f"[c1]scale={small_w}:{small_h}:force_original_aspect_ratio=increase,"
                         f"crop={small_w}:{small_h},gblur=sigma=10,scale={W}:{H},"
                         f"drawbox=c=black@0.45:t=fill,setsar=1[bg]")
            graph.append(f"[c2]scale={art}:{art}:force_original_aspect_ratio=increase,crop={art}:{art},setsar=1[art]")
            graph.append(f"[bg][art]overlay=(W-w)/2:{art_y}[b1]")
        else:
            wave_h = _even(min(H * 0.3, free * 0.8))
            wave_y = y + (free - wave_h) // 2
            graph.append(f"color=c=0x1d2233:s={W}x{H}:r={fps}:d={dur:.3f},format=yuv420p[b1]")
        graph.append(f"[0:a]{','.join(afilters)},asplit=2[aw][aout]")
        graph.append(f"[aw]showwaves=s={W}x{wave_h}:mode=cline:rate={fps}:colors=white:scale=sqrt,"
                     f"format=rgba,colorchannelmixer=aa=0.85[wave]")
        graph.append(f"[b1][wave]overlay=0:{wave_y}:shortest=1[v0]")
        audio_label = None          # audio chain already built above
    else:
        src_aspect = info.aspect
        audio_label = "[0:a]" if info.has_audio else None
        if not preset.size:
            graph.append(f"[0:v]scale={W}:{H},setsar=1[v0]")
            caption_margin = _even(H * 0.08)
        elif job.framing == "crop":
            graph.append(f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1[v0]")
            title_y = _even(H * 0.08)
            title_boxed = True
            caption_margin = _even(H * (0.2 if portrait else 0.08))
        else:
            if src_aspect > W / H:     # source is wider than the frame: empty space above and below
                fg_w, fg_h = W, _even(W / src_aspect)
            else:
                fg_w, fg_h = _even(H * src_aspect), H
            if job.framing == "pad":
                graph.append(f"[0:v]scale={fg_w}:{fg_h},setsar=1,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=black[v0]")
            else:
                small_w, small_h = _even(W / 4), _even(H / 4)
                graph.append("[0:v]split=2[bgs][fgs]")
                graph.append(f"[bgs]scale={small_w}:{small_h}:force_original_aspect_ratio=increase,"
                             f"crop={small_w}:{small_h},gblur=sigma=8,scale={W}:{H},"
                             f"drawbox=c=black@0.35:t=fill,setsar=1[bg]")
                graph.append(f"[fgs]scale={fg_w}:{fg_h},setsar=1[fg]")
                graph.append("[bg][fg]overlay=(W-w)/2:(H-h)/2[v0]")
            top_space = (H - fg_h) // 2
            if top_space > max(H * 0.12, title_h * 1.2):
                title_y = _even(max((top_space - title_h) / 2, H * 0.03))
                caption_margin = _even(max(top_space * 0.45, H * 0.05))
            else:
                title_y = _even(H * 0.06)
                title_boxed = True
                caption_margin = _even(H * 0.08)

    current = "[v0]"
    steps = []
    if title_text and title_y is not None:
        tfile = tmpdir / "title.txt"
        tfile.write_text(title_text, encoding="utf-8")
        steps.append(_drawtext(tfile, tsize, str(title_y), boxed=title_boxed,
                               font=font))
        if sub_text and sub_y is not None:
            sfile = tmpdir / "subtitle.txt"
            sfile.write_text(_wrap(sub_text, int(W * 0.86), ssize, 1), encoding="utf-8")
            steps.append(_drawtext(sfile, ssize, str(sub_y), boxed=False, font=_font_file(False),
                                   color="white@0.8"))

    chunks = []
    if job.captions and job.segments:
        chunks = caption_chunks(job.segments, job.start, job.end, max_chars=26 if portrait else 40)
        if chunks:
            ass = tmpdir / "captions.ass"
            ass.write_text(build_ass(chunks, W, H, size=job.caption_size, uppercase=job.caption_uppercase,
                                     margin_v=caption_margin), encoding="utf-8")
            steps.append(f"ass=filename='{ass}'")
    if job.save_srt and chunks:
        Path(job.output).with_suffix(".srt").write_text(build_srt(chunks), encoding="utf-8")
    if fade > 0:
        steps += [f"fade=t=in:st=0:d={fade:.3f}", f"fade=t=out:st={dur - fade:.3f}:d={fade:.3f}"]
    if not audiogram and fps != round(info.fps or 30):
        steps.append(f"fps={fps}")
    steps.append("format=yuv420p")
    graph.append(f"{current}{','.join(steps)}[vout]")

    maps = ["-map", "[vout]"]
    if audio_label:
        graph.append(f"{audio_label}{','.join(afilters)}[aout]")
    if audio_label or audiogram:
        maps += ["-map", "[aout]"]

    encoders = media.capabilities()["encoders"]
    if not encoders or "libx264" in encoders:
        vcodec = ["-c:v", "libx264", "-preset", "medium", "-crf", "20", "-profile:v", "high"]
    else:
        vcodec = ["-c:v", "mpeg4", "-q:v", "3"]
    cmd += ["-filter_complex", ";".join(graph), *maps, "-t", f"{dur:.3f}", *vcodec,
            "-r", str(fps), "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", job.output]
    return cmd


class Exporter:
    """Runs one ClipJob. progress(fraction) is called from the worker thread."""

    def __init__(self, job: ClipJob):
        self.job = job
        self.cancel_event = threading.Event()
        self._proc: subprocess.Popen | None = None

    def cancel(self):
        self.cancel_event.set()
        if self._proc and self._proc.poll() is None:
            self._proc.kill()

    def run(self, progress=None) -> str:
        job = self.job
        Path(job.output).parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="podsnip-") as tmp:
            tmpdir = Path(tmp)
            cmd = build_command(job, tmpdir)
            errlog = tmpdir / "ffmpeg.log"
            with open(errlog, "wb") as err:
                self._proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=err, text=True)
                best = 0.0
                for line in self._proc.stdout:
                    if self.cancel_event.is_set():
                        break
                    key, _, value = line.strip().partition("=")
                    if key == "out_time_us" and value.isdigit() and progress:
                        frac = min(int(value) / 1e6 / max(job.duration, 0.001), 1.0)
                        if frac > best + 0.004:
                            best = frac
                            progress(frac)
                self._proc.stdout.close()
                code = self._proc.wait()
            if self.cancel_event.is_set():
                Path(job.output).unlink(missing_ok=True)
                raise ClipError("Export cancelled.")
            if code != 0:
                Path(job.output).unlink(missing_ok=True)
                tail = errlog.read_text(errors="replace").strip().splitlines()[-8:]
                raise ClipError("ffmpeg failed:\n" + "\n".join(tail))
        if progress:
            progress(1.0)
        return job.output
