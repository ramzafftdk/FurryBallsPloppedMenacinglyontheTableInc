"""ffprobe/ffmpeg helpers: media info, still frames, cover art, waveform peaks."""

from __future__ import annotations

import functools
import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
from array import array
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

from .util import CACHE_DIR

FFMPEG = os.environ.get("PODSNIP_FFMPEG", "ffmpeg")
FFPROBE = os.environ.get("PODSNIP_FFPROBE", "ffprobe")
WAVEFORM_RATE = 100          # peaks per second of audio
_WAVE_SAMPLE_RATE = 8000     # decode rate used to compute peaks


class MediaError(Exception):
    pass


@dataclass
class MediaInfo:
    path: str
    duration: float = 0.0
    has_audio: bool = False
    has_video: bool = False        # a real video stream (not just cover art)
    has_cover: bool = False        # embedded album art
    width: int = 0                 # display width (rotation + sample aspect applied)
    height: int = 0
    fps: float = 0.0
    video_codec: str = ""
    audio_codec: str = ""
    format_name: str = ""
    title: str = ""
    artist: str = ""
    album: str = ""
    date: str = ""

    @property
    def aspect(self) -> float:
        return self.width / self.height if self.width and self.height else 16 / 9


def check_tools() -> str | None:
    """Return an error message if ffmpeg/ffprobe are missing."""
    missing = [t for t in (FFMPEG, FFPROBE) if not shutil.which(t)]
    return f"Missing required program(s): {', '.join(missing)}. Install ffmpeg." if missing else None


def probe(path: str) -> MediaInfo:
    try:
        out = subprocess.run(
            [FFPROBE, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
            capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise MediaError(f"ffprobe failed: {e}") from e
    if out.returncode != 0:
        raise MediaError(out.stderr.strip() or f"Not a media file: {path}")
    data = json.loads(out.stdout or "{}")
    fmt = data.get("format", {})
    tags = {k.lower(): v for k, v in (fmt.get("tags") or {}).items()}
    info = MediaInfo(path=str(path), format_name=fmt.get("format_name", ""),
                     title=tags.get("title", ""), artist=tags.get("artist", "") or tags.get("album_artist", ""),
                     album=tags.get("album", ""), date=tags.get("date", ""))
    try:
        info.duration = float(fmt.get("duration") or 0)
    except ValueError:
        info.duration = 0.0
    for st in data.get("streams", []):
        kind = st.get("codec_type")
        if kind == "audio" and not info.has_audio:
            info.has_audio = True
            info.audio_codec = st.get("codec_name", "")
            if not info.duration:
                info.duration = float(st.get("duration") or 0)
        elif kind == "video":
            disp = st.get("disposition") or {}
            if disp.get("attached_pic") or st.get("codec_name") in ("mjpeg", "png") and _single_frame(st):
                info.has_cover = True
                continue
            if info.has_video:
                continue
            info.has_video = True
            info.video_codec = st.get("codec_name", "")
            w, h = int(st.get("width") or 0), int(st.get("height") or 0)
            sar = st.get("sample_aspect_ratio") or "1:1"
            try:
                num, den = (int(x) for x in sar.split(":"))
                if num > 0 and den > 0 and num != den:
                    w = int(round(w * num / den))
            except ValueError:
                pass
            rotation = 0
            for sd in st.get("side_data_list") or []:
                if "rotation" in sd:
                    rotation = int(float(sd["rotation"]))
            if abs(rotation) % 180 == 90:
                w, h = h, w
            info.width, info.height = w, h
            try:
                info.fps = float(Fraction(st.get("avg_frame_rate") or st.get("r_frame_rate") or "0/1"))
            except (ValueError, ZeroDivisionError):
                info.fps = 0.0
            if not info.fps or info.fps > 240:
                info.fps = 30.0
            if not info.duration:
                info.duration = float(st.get("duration") or 0)
    if not info.has_audio and not info.has_video:
        raise MediaError("The file has no audio or video streams.")
    return info


def _single_frame(stream: dict) -> bool:
    try:
        return int(stream.get("nb_frames") or 0) <= 1
    except ValueError:
        return False


@functools.lru_cache(maxsize=1)
def capabilities() -> dict:
    """Which encoders and filters this ffmpeg build has."""
    def names(flag: str, col: int) -> set[str]:
        try:
            out = subprocess.run([FFMPEG, "-hide_banner", flag], capture_output=True, text=True, timeout=20).stdout
        except (OSError, subprocess.TimeoutExpired):
            return set()
        result = set()
        for line in out.splitlines():
            parts = line.split()
            if len(parts) > col and not line.startswith(" ="):
                result.add(parts[col])
        return result
    return {"encoders": names("-encoders", 1), "filters": names("-filters", 1)}


def fit_size(width: int, height: int, max_w: int, max_h: int) -> tuple[int, int]:
    if not width or not height:
        return max_w, max_h
    scale = min(max_w / width, max_h / height, 1.0)
    w = max(2, int(width * scale) // 2 * 2)
    h = max(2, int(height * scale) // 2 * 2)
    return w, h


def grab_frame(path: str, t: float, w: int, h: int) -> bytes | None:
    """Return one RGB24 frame of size w x h at time t (or None)."""
    cmd = [FFMPEG, "-nostdin", "-v", "error", "-ss", f"{max(t, 0):.3f}", "-i", str(path), "-map", "0:v:0",
           "-frames:v", "1", "-vf", f"scale={w}:{h}:flags=bilinear,setsar=1", "-f", "rawvideo",
           "-pix_fmt", "rgb24", "-"]
    try:
        out = subprocess.run(cmd, capture_output=True, timeout=30).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    return out if len(out) == w * h * 3 else None


def extract_cover(path: str, max_size: int = 1024) -> bytes | None:
    """Embedded album art as PNG bytes, if any."""
    cmd = [FFMPEG, "-nostdin", "-v", "error", "-i", str(path), "-an", "-map", "0:v:0", "-frames:v", "1",
           "-vf", f"scale='min({max_size},iw)':-2", "-f", "image2pipe", "-c:v", "png", "-"]
    try:
        out = subprocess.run(cmd, capture_output=True, timeout=30).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    return out if out.startswith(b"\x89PNG") else None


def file_key(path: str) -> str:
    st = os.stat(path)
    return hashlib.sha1(f"{os.path.abspath(path)}|{st.st_size}|{int(st.st_mtime)}".encode()).hexdigest()


def waveform_cache(path: str) -> Path:
    return CACHE_DIR / "waveforms" / f"{file_key(path)}.peaks"


def compute_waveform(path: str, progress=None, cancel: threading.Event | None = None,
                     duration: float = 0) -> bytes:
    """Peak amplitude (0-255) for every 1/WAVEFORM_RATE second of audio. Cached on disk."""
    cache = waveform_cache(path)
    if cache.exists():
        return cache.read_bytes()
    cmd = [FFMPEG, "-nostdin", "-v", "error", "-i", str(path), "-map", "0:a:0", "-ac", "1",
           "-ar", str(_WAVE_SAMPLE_RATE), "-f", "s16le", "-acodec", "pcm_s16le", "-"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    per_peak = _WAVE_SAMPLE_RATE // WAVEFORM_RATE
    chunk_samples = per_peak * WAVEFORM_RATE * 10          # 10 seconds per read
    peaks = bytearray()
    carry = b""
    try:
        while True:
            if cancel is not None and cancel.is_set():
                proc.kill()
                raise MediaError("cancelled")
            data = proc.stdout.read(chunk_samples * 2)
            if not data:
                break
            data = carry + data
            usable = len(data) - len(data) % (per_peak * 2)
            carry = data[usable:]
            samples = array("h")
            samples.frombytes(data[:usable])
            if samples.itemsize == 2 and sys.byteorder == "big":
                samples.byteswap()
            for i in range(0, len(samples), per_peak):
                window = samples[i:i + per_peak]
                peak = max(max(window), -min(window))
                peaks.append(min(255, peak >> 7))
            if progress and duration:
                progress(min(len(peaks) / WAVEFORM_RATE / duration, 1.0))
    finally:
        proc.stdout.close()
        proc.wait()
    result = bytes(peaks)
    try:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(result)
    except OSError:
        pass
    return result
