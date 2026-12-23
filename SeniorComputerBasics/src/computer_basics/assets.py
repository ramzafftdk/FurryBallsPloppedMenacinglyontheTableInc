"""Practice files the lessons put on the computer, all made here (nothing downloaded)."""
from __future__ import annotations

import io
import math
import os
import struct
import wave
import zipfile
from pathlib import Path

from .state import data_dir
from .system_info import user_folder

SUNFLOWER_NAME = "Practice photo - sunflower.png"
ZIP_NAME = "Practice bundle.zip"


def sunflower_png_bytes(size: int = 480) -> bytes:
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, Qt
    from PySide6.QtGui import QColor, QImage, QPainter

    img = QImage(size, size, QImage.Format.Format_RGB32)
    img.fill(QColor("#bfe3ff"))
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    c = QPointF(size / 2, size * 0.42)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#3f8f3a"))
    p.drawRect(int(size * 0.48), int(size * 0.5), int(size * 0.04), int(size * 0.5))
    p.setBrush(QColor("#f5c518"))
    for i in range(16):
        a = i * math.pi * 2 / 16
        p.drawEllipse(QPointF(c.x() + math.cos(a) * size * 0.2, c.y() + math.sin(a) * size * 0.2),
                      size * 0.09, size * 0.09)
    p.setBrush(QColor("#6b3e14"))
    p.drawEllipse(c, size * 0.16, size * 0.16)
    p.end()
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    return bytes(ba.data())


def ensure_sunflower() -> Path:
    path = user_folder("pictures") / SUNFLOWER_NAME
    if not path.exists():
        path.write_bytes(sunflower_png_bytes())
    return path


def ensure_zip() -> Path:
    path = user_folder("downloads") / ZIP_NAME
    if not path.exists():
        mem = io.BytesIO()
        with zipfile.ZipFile(mem, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("Practice bundle/Read me.txt",
                       "Well done! You opened a zip file.\r\nThis practice file came from the Computer Basics app.\r\n")
            z.writestr("Practice bundle/Sunflower.png", sunflower_png_bytes(240))
        path.write_bytes(mem.getvalue())
    return path


def prepare(names: list[str]) -> None:
    for n in names:
        if n == "sunflower":
            ensure_sunflower()
        elif n == "zip":
            ensure_zip()


def _write_wav(path: Path, notes: list[tuple[float, float]], volume: float = 0.35) -> Path:
    rate = 22050
    frames = bytearray()
    for freq, secs in notes:
        n = int(rate * secs)
        for i in range(n):
            env = min(1.0, i / 600, (n - i) / 1500)
            v = 0 if freq == 0 else math.sin(2 * math.pi * freq * i / rate) * volume * env
            frames += struct.pack("<h", int(v * 32767))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(frames))
    return path


def tune_wav() -> Path:
    path = data_dir() / "gentle-tune.wav"
    if not path.exists():
        c, d, e, g, a, c2 = 261.6, 293.7, 329.6, 392.0, 440.0, 523.3
        melody = [(c, .45), (e, .45), (g, .45), (a, .45), (g, .9), (e, .45), (d, .45), (c, .9),
                  (e, .45), (g, .45), (c2, .45), (a, .45), (g, 1.2), (0, .5)]
        _write_wav(path, melody)
    return path


def play_loop(path: Path) -> None:
    """Play a WAV file on repeat with Windows' own sound player (no extra libraries)."""
    if os.environ.get("COMPUTER_BASICS_NO_SPEECH"):
        return  # tests stay silent
    try:
        import winsound
        winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_LOOP)
    except Exception:
        pass


def stop_sound() -> None:
    try:
        import winsound
        winsound.PlaySound(None, 0)
    except Exception:
        pass


def beep_wav() -> Path:
    path = data_dir() / "practice-alarm.wav"
    if not path.exists():
        _write_wav(path, [(880, .25), (0, .15), (880, .25), (0, .6)], volume=0.12)
    return path
