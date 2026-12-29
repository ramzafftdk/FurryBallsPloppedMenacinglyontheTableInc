"""Shared helpers: paths, settings, time parsing/formatting, filenames."""

from __future__ import annotations

import json
import os
import re
import shutil
import threading
from pathlib import Path

APP_ID = "local.Podsnip"
APP_NAME = "Podsnip"
VERSION = "0.1.0"


def _xdg(var: str, default: str) -> Path:
    value = os.environ.get(var)
    return Path(value) if value else Path.home() / default


_HOME_OVERRIDE = os.environ.get("PODSNIP_HOME")
if _HOME_OVERRIDE:
    _root = Path(_HOME_OVERRIDE)
    DATA_DIR = _root / "data"
    CACHE_DIR = _root / "cache"
    CONFIG_DIR = _root / "config"
else:
    DATA_DIR = _xdg("XDG_DATA_HOME", ".local/share") / "podsnip"
    CACHE_DIR = _xdg("XDG_CACHE_HOME", ".cache") / "podsnip"
    CONFIG_DIR = _xdg("XDG_CONFIG_HOME", ".config") / "podsnip"

DB_PATH = DATA_DIR / "library.db"


def default_clips_dir() -> Path:
    if _HOME_OVERRIDE:
        return Path(_HOME_OVERRIDE) / "clips"
    videos = Path.home() / "Videos"
    return (videos if videos.is_dir() else Path.home()) / "Podsnip"


def ensure_dirs() -> None:
    for d in (DATA_DIR, CACHE_DIR, CONFIG_DIR, DATA_DIR / "media",
              CACHE_DIR / "waveforms", CACHE_DIR / "images"):
        d.mkdir(parents=True, exist_ok=True)


# --------------------------------------------------------------------------- settings

DEFAULT_SETTINGS = {
    "clips_dir": "",               # empty -> default_clips_dir()
    "media_dir": "",               # empty -> DATA_DIR/media
    "preset": "vertical",
    "framing": "blur",
    "captions": True,
    "caption_size": 0,             # 0 -> automatic
    "caption_uppercase": False,
    "normalize": True,
    "fade": 0.25,
    "title_overlay": True,
    "save_srt": False,
    "pad_before": 0.3,             # seconds added when clipping from a transcript line
    "pad_after": 0.4,
    "whisper_backend": "auto",
    "whisper_model": "base",
    "whisper_cpp_model": "",
    "volume": 0.9,
}


class Settings:
    def __init__(self, path: Path | None = None):
        self.path = path or (CONFIG_DIR / "settings.json")
        self._lock = threading.Lock()
        self.data = dict(DEFAULT_SETTINGS)
        try:
            loaded = json.loads(self.path.read_text())
            if isinstance(loaded, dict):
                self.data.update({k: v for k, v in loaded.items() if k in DEFAULT_SETTINGS})
        except (OSError, ValueError):
            pass

    def __getitem__(self, key):
        return self.data.get(key, DEFAULT_SETTINGS.get(key))

    def __setitem__(self, key, value):
        self.data[key] = value
        self.save()

    def save(self):
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, indent=2))
            tmp.replace(self.path)

    @property
    def clips_dir(self) -> Path:
        return Path(self["clips_dir"]).expanduser() if self["clips_dir"] else default_clips_dir()

    @property
    def media_dir(self) -> Path:
        return Path(self["media_dir"]).expanduser() if self["media_dir"] else DATA_DIR / "media"


# --------------------------------------------------------------------------- time

_NUM = r"\d+(?:\.\d*)?|\.\d+"
_HMS_RE = re.compile(rf"^(?:({_NUM})h)?(?:({_NUM})m(?!s))?(?:({_NUM})s)?(?:({_NUM})ms)?$")


def parse_time(text: str) -> float:
    """Parse '1:02:03.5', '62:03', '3723.5', '1h2m3s', '90s', '1500ms' into seconds."""
    s = str(text).strip().lower().replace(",", ".").replace(" ", "")
    if not s:
        raise ValueError("empty time")
    if ":" in s:
        parts = s.split(":")
        if len(parts) > 3 or any(not re.fullmatch(_NUM, p) for p in parts):
            raise ValueError(f"bad time: {text!r}")
        total = 0.0
        for i, p in enumerate(parts):
            v = float(p)
            if i > 0 and v >= 60:
                raise ValueError(f"bad time: {text!r}")
            total = total * 60 + v
        return total
    if re.fullmatch(_NUM, s):
        return float(s)
    m = _HMS_RE.fullmatch(s)
    if not m or not any(m.groups()):
        raise ValueError(f"bad time: {text!r}")
    h, mi, sec, ms = (float(g) if g else 0.0 for g in m.groups())
    return h * 3600 + mi * 60 + sec + ms / 1000


def format_time(t: float | None, decimals: int = 1, force_hours: bool = False) -> str:
    if t is None:
        return "--:--"
    t = max(0.0, float(t))
    scale = 10 ** decimals
    total = round(t * scale)
    whole, frac = divmod(total, scale)
    h, rem = divmod(whole, 3600)
    m, s = divmod(rem, 60)
    body = f"{h}:{m:02d}:{s:02d}" if (h or force_hours) else f"{m}:{s:02d}"
    return f"{body}.{frac:0{decimals}d}" if decimals else body


def format_duration(t: float | None) -> str:
    """Human friendly: '1h 02m', '12m 30s', '45s'."""
    if not t:
        return ""
    t = int(round(t))
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}h {m:02d}m"
    if m:
        return f"{m}m {s:02d}s"
    return f"{s}s"


# --------------------------------------------------------------------------- files

_BAD_CHARS = re.compile(r'[\x00-\x1f/\\:*?"<>|]+')


def safe_filename(name: str, max_len: int = 120) -> str:
    name = _BAD_CHARS.sub(" ", name or "").strip()
    name = re.sub(r"\s+", " ", name).strip(" .")
    return (name[:max_len].rstrip(" .") or "untitled")


def unique_path(path: Path) -> Path:
    if not path.exists():
        return path
    stem, suffix = path.stem, path.suffix
    for i in range(2, 10000):
        candidate = path.with_name(f"{stem} ({i}){suffix}")
        if not candidate.exists():
            return candidate
    raise OSError(f"could not find a free filename for {path}")


def free_space(path: Path) -> int | None:
    """Free bytes on the disk that holds path (which may not exist yet)."""
    p = Path(path).expanduser()
    while not p.exists() and p != p.parent:
        p = p.parent
    try:
        return shutil.disk_usage(p).free
    except OSError:
        return None


def human_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


MEDIA_EXTENSIONS = {
    ".mp3", ".m4a", ".m4b", ".aac", ".ogg", ".oga", ".opus", ".flac", ".wav", ".wma", ".aiff", ".aif",
    ".mp4", ".m4v", ".mkv", ".webm", ".mov", ".avi", ".wmv", ".flv", ".ts", ".mts", ".m2ts", ".mpg",
    ".mpeg", ".3gp",
}


BACKGROUND_NICE = 10


def lower_thread_priority(nice: int = BACKGROUND_NICE):
    """Run the calling thread at a lower CPU priority, so background work such as transcription
    gives way to the window. Threads and programs it starts afterwards inherit this. With nothing
    else wanting the CPU it still runs at full speed. Call it only on a worker thread."""
    try:
        os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), nice)
    except (AttributeError, OSError):
        pass
