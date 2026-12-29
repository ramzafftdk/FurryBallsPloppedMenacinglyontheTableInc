"""Transcripts: parsing SRT/VTT/JSON, quote search, caption generation, optional Whisper transcription."""

from __future__ import annotations

import importlib.util
import json
import re
import shutil
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from .media import FFMPEG
from .util import format_time


@dataclass
class Segment:
    start: float
    end: float
    text: str
    speaker: str = ""


class TranscriptError(Exception):
    pass


# --------------------------------------------------------------------------- parsing

_TS = re.compile(r"(?:(\d+):)?(\d{1,2}):(\d{1,2})(?:[.,](\d{1,3}))?")


def _ts(value: str) -> float:
    m = _TS.fullmatch(value.strip())
    if not m:
        raise ValueError(value)
    h, mi, s, frac = m.groups()
    return int(h or 0) * 3600 + int(mi) * 60 + int(s) + (int(frac.ljust(3, "0")) / 1000 if frac else 0)


_CUE = re.compile(r"^\s*([\d:.,]+)\s*-->\s*([\d:.,]+)")
_TAGS = re.compile(r"<[^>]*>|\{\\[^}]*\}")
_VTT_VOICE = re.compile(r"<v(?:\.[^ >]*)?\s+([^>]+)>")


def _parse_cues(text: str, vtt: bool) -> list[Segment]:
    segments: list[Segment] = []
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    i = 0
    while i < len(lines):
        m = _CUE.match(lines[i])
        if not m:
            i += 1
            continue
        try:
            start, end = _ts(m.group(1)), _ts(m.group(2))
        except ValueError:
            i += 1
            continue
        i += 1
        body = []
        while i < len(lines) and lines[i].strip():
            if _CUE.match(lines[i]):
                break
            body.append(lines[i])
            i += 1
        raw = " ".join(body)
        speaker = ""
        if vtt:
            v = _VTT_VOICE.search(raw)
            if v:
                speaker = v.group(1).strip()
        clean = re.sub(r"\s+", " ", _TAGS.sub("", raw)).strip()
        if not speaker:
            sm = re.match(r"^([A-Z][\w .'-]{0,30}):\s+(.*)$", clean)
            if sm and len(sm.group(1).split()) <= 3:
                speaker, clean = sm.group(1), sm.group(2)
        if clean:
            segments.append(Segment(start, max(end, start), clean, speaker))
    return segments


def parse_srt(text: str) -> list[Segment]:
    return _parse_cues(text, vtt=False)


def parse_vtt(text: str) -> list[Segment]:
    return _parse_cues(text, vtt=True)


def parse_json(text: str) -> list[Segment]:
    try:
        data = json.loads(text)
    except ValueError as e:
        raise TranscriptError(f"Invalid JSON transcript: {e}") from e
    items = data.get("segments") if isinstance(data, dict) else data
    if not isinstance(items, list):
        raise TranscriptError("JSON transcript has no 'segments' list.")
    out = []
    for it in items:
        if not isinstance(it, dict):
            continue
        start = it.get("startTime", it.get("start"))
        end = it.get("endTime", it.get("end", start))
        body = it.get("body", it.get("text", ""))
        if start is None or not str(body).strip():
            continue
        try:
            out.append(Segment(float(start), float(end), str(body).strip(), str(it.get("speaker") or "")))
        except (TypeError, ValueError):
            continue
    return out


def parse_transcript(data: str | bytes, hint: str = "") -> list[Segment]:
    if isinstance(data, bytes):
        data = data.decode("utf-8-sig", errors="replace")
    data = data.lstrip("﻿")
    hint = (hint or "").lower()
    head = data.lstrip()[:20]
    if "json" in hint or head.startswith(("{", "[")):
        segs = parse_json(data)
    elif "vtt" in hint or head.startswith("WEBVTT"):
        segs = parse_vtt(data)
    elif "-->" in data:
        segs = parse_srt(data)
    else:
        raise TranscriptError("Unsupported transcript format. Use SRT, WebVTT or JSON (with timings).")
    segs.sort(key=lambda s: s.start)
    return tidy_segments(segs)


def tidy_segments(segs: list[Segment]) -> list[Segment]:
    """Merge word-level transcripts (common in Podcasting 2.0 JSON) into sentence-sized lines."""
    if not segs:
        return segs
    avg_words = sum(len(s.text.split()) for s in segs) / len(segs)
    if avg_words >= 4:
        return segs
    merged: list[Segment] = []
    cur: Segment | None = None
    for s in segs:
        if cur is not None:
            gap = s.start - cur.end
            sentence_done = cur.text.rstrip().endswith((".", "?", "!")) and len(cur.text) >= 40
            if s.speaker != cur.speaker or gap > 1.5 or sentence_done or len(cur.text) > 220:
                merged.append(cur)
                cur = None
        if cur is None:
            cur = Segment(s.start, s.end, s.text, s.speaker)
        else:
            joiner = "" if s.text[:1] in ",.!?;:'" else " "
            cur.text += joiner + s.text
            cur.end = max(cur.end, s.end)
    if cur is not None:
        merged.append(cur)
    return merged


def segments_from_rows(rows) -> list[Segment]:
    return [Segment(r["start"], r["end"], r["text"], r.get("speaker", "")) for r in rows]


# --------------------------------------------------------------------------- search

_WORD = re.compile(r"[\w']+", re.UNICODE)


def _norm_words(text: str) -> list[str]:
    return [w.strip("'").lower() for w in _WORD.findall(text) if w.strip("'")]


def find_quote(segments: list[Segment], query: str, max_span: int = 4) -> list[tuple[int, int]]:
    """Find a phrase in the transcript, allowing it to cross up to max_span consecutive segments.

    Returns (first_index, last_index) pairs of segments covering each occurrence.
    """
    needle = _norm_words(query)
    if not needle:
        return []
    words: list[str] = []
    owner: list[int] = []
    for i, s in enumerate(segments):
        for w in _norm_words(s.text):
            words.append(w)
            owner.append(i)
    hits = []
    n = len(needle)
    last_partial = needle[-1]
    for i in range(len(words) - n + 1):
        if words[i:i + n - 1] == needle[:-1] and words[i + n - 1].startswith(last_partial):
            a, b = owner[i], owner[i + n - 1]
            if b - a < max_span and (not hits or hits[-1] != (a, b)):
                hits.append((a, b))
    return hits


# --------------------------------------------------------------------------- captions

def caption_chunks(segments: list[Segment], start: float, end: float, max_chars: int = 32,
                   max_dur: float = 3.0) -> list[tuple[float, float, str]]:
    """Split transcript lines into short, readable caption chunks, relative to the clip start."""
    words: list[tuple[float, float, str]] = []
    for s in segments:
        if s.end < start or s.start > end:
            continue
        toks = s.text.split()
        if not toks:
            continue
        total_chars = sum(len(t) + 1 for t in toks)
        dur = max(s.end - s.start, 0.01)
        pos = 0
        for t in toks:
            w0 = s.start + dur * pos / total_chars
            pos += len(t) + 1
            w1 = s.start + dur * pos / total_chars
            if w1 >= start and w0 <= end:
                words.append((w0, w1, t))
    chunks: list[tuple[float, float, str]] = []
    cur: list[tuple[float, float, str]] = []

    def flush():
        if cur:
            chunks.append((cur[0][0], cur[-1][1], " ".join(w[2] for w in cur)))
            cur.clear()

    for w in words:
        if cur:
            text_len = sum(len(x[2]) + 1 for x in cur) + len(w[2])
            if text_len > max_chars or (w[1] - cur[0][0]) > max_dur or (w[0] - cur[-1][1]) > 0.8:
                flush()
        cur.append(w)
        if w[2].endswith((".", "?", "!")):
            flush()
    flush()
    out = []
    for i, (a, b, text) in enumerate(chunks):
        # keep each caption up until the next one starts (avoids flicker), but not past a long pause
        nxt = chunks[i + 1][0] if i + 1 < len(chunks) else b
        b = min(max(b, nxt if nxt - b < 0.6 else b), end)
        a, b = max(a, start) - start, b - start
        if b - a > 0.05:
            out.append((round(a, 3), round(b, 3), text))
    return out


def _ass_time(t: float) -> str:
    cs = int(round(max(t, 0) * 100))
    h, rem = divmod(cs, 360000)
    m, rem = divmod(rem, 6000)
    s, cs = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _ass_escape(text: str) -> str:
    return text.replace("\\", "/").replace("{", "(").replace("}", ")").replace("\n", "\\N")


def default_caption_size(width: int, height: int, size: int = 0) -> int:
    return size or max(24, int(min(width, height) * (0.065 if height > width else 0.055)))


def build_ass(chunks, width: int, height: int, font: str = "Sans", size: int = 0, uppercase: bool = False,
              margin_v: int | None = None, highlight: str = "&H00FFFFFF") -> str:
    size = default_caption_size(width, height, size)
    margin_v = margin_v if margin_v is not None else int(height * (0.22 if height > width else 0.08))
    outline = max(2, size // 12)
    header = (
        "[Script Info]\nScriptType: v4.00+\n"
        f"PlayResX: {width}\nPlayResY: {height}\nScaledBorderAndShadow: yes\nWrapStyle: 0\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, "
        "Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Default,{font},{size},{highlight},&H000000FF,&H00000000,&H96000000,-1,0,0,0,100,100,0,0,1,"
        f"{outline},{max(1, outline // 2)},2,{int(width * 0.07)},{int(width * 0.07)},{margin_v},1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    lines = []
    for a, b, text in chunks:
        text = text.upper() if uppercase else text
        lines.append(f"Dialogue: 0,{_ass_time(a)},{_ass_time(b)},Default,,0,0,0,,{_ass_escape(text)}")
    return header + "\n".join(lines) + "\n"


def _srt_time(t: float) -> str:
    ms = int(round(max(t, 0) * 1000))
    h, rem = divmod(ms, 3600000)
    m, rem = divmod(rem, 60000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def build_srt(chunks) -> str:
    return "\n".join(f"{i}\n{_srt_time(a)} --> {_srt_time(b)}\n{text}\n"
                     for i, (a, b, text) in enumerate(chunks, 1))


# --------------------------------------------------------------------------- whisper (optional)

WHISPER_CPP_BINARIES = ("whisper-cli", "whisper-cpp", "whisper.cpp")


def available_backends() -> dict[str, str]:
    """Speech-to-text engines that are installed. Keys are backend ids."""
    found = {}
    if importlib.util.find_spec("faster_whisper"):
        found["faster-whisper"] = "faster-whisper (Python)"
    if importlib.util.find_spec("whisper"):
        found["openai-whisper"] = "OpenAI Whisper (Python)"
    for name in WHISPER_CPP_BINARIES:
        if shutil.which(name):
            found["whisper.cpp"] = f"whisper.cpp ({name})"
            break
    return found


_KEPT_MODELS: dict[str, object] = {}
_KEPT_LOCK = threading.Lock()


def release_models():
    """Free speech models kept loaded by transcribe(..., keep_model=True)."""
    with _KEPT_LOCK:
        _KEPT_MODELS.clear()


def transcribe(path: str, backend: str = "auto", model: str = "base", cpp_model: str = "",
               duration: float = 0, progress=None, cancel: threading.Event | None = None,
               status=None, keep_model: bool = False, resume: list[Segment] | None = None,
               checkpoint=None) -> list[Segment]:
    """progress(fraction | None) and status(text) are called from the worker thread.

    keep_model=True keeps a faster-whisper model loaded for the next call (for batches);
    call release_models() afterwards to free the memory.

    With faster-whisper, resume (segments from an interrupted run) continues after its last segment
    instead of starting over, and checkpoint(segments_so_far, final) is called after every new
    segment (final=True once more when cancelled) so the caller can save progress.
    """
    backends = available_backends()
    if backend == "auto":
        for candidate in ("faster-whisper", "whisper.cpp", "openai-whisper"):
            if candidate in backends and (candidate != "whisper.cpp" or cpp_model):
                backend = candidate
                break
        else:
            raise TranscriptError(
                "No speech-to-text engine found. Install faster-whisper (recommended) or whisper.cpp, "
                "or import an existing SRT/VTT transcript instead.")
    if backend not in backends:
        raise TranscriptError(f"Transcription engine '{backend}' is not installed.")
    if backend == "faster-whisper":
        return _transcribe_faster_whisper(path, model, duration, progress, cancel, status, keep_model,
                                          resume, checkpoint)
    if backend == "openai-whisper":
        return _transcribe_openai(path, model, progress)
    return _transcribe_cpp(path, cpp_model, progress, cancel)


def _cancelled(cancel):
    if cancel is not None and cancel.is_set():
        raise TranscriptError("Transcription cancelled.")


def decode_audio_16k(path: str, cancel: threading.Event | None = None, start: float = 0):
    """Decode any file ffmpeg can read into 16 kHz mono float32 samples (what Whisper expects),
    from `start` seconds on.

    Done with ffmpeg rather than faster-whisper's own PyAV decoder, which breaks whenever PyAV
    changes its API and supports fewer formats.
    """
    import numpy as np  # installed alongside faster-whisper

    seek = ["-ss", f"{start:.3f}"] if start > 0 else []
    proc = subprocess.Popen([FFMPEG, "-nostdin", "-v", "error", *seek, "-i", str(path), "-map", "0:a:0", "-ac", "1",
                             "-ar", "16000", "-f", "f32le", "-acodec", "pcm_f32le", "-"],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL)
    buf = bytearray()
    try:
        while True:
            if cancel is not None and cancel.is_set():
                proc.kill()
                _cancelled(cancel)
            chunk = proc.stdout.read(1 << 20)
            if not chunk:
                break
            buf += chunk
        err = proc.stderr.read().decode(errors="replace").strip()
    finally:
        proc.stdout.close()
        proc.stderr.close()
        code = proc.wait()
    if code != 0:
        if "matches no streams" in err:
            raise TranscriptError("This file has no audio track, so there's nothing to transcribe.")
        raise TranscriptError(f"Couldn't decode the audio: {err[-300:] or f'ffmpeg exited with {code}'}")
    usable = len(buf) - len(buf) % 4
    return np.frombuffer(buf, dtype=np.float32, count=usable // 4)


def _model_is_cached(name: str) -> bool:
    try:
        from faster_whisper.utils import download_model  # type: ignore

        download_model(name, local_files_only=True)
        return True
    except Exception:  # noqa: BLE001 - any failure just means "not cached yet"
        return False


def _transcribe_faster_whisper(path, model, duration, progress, cancel, status=None, keep_model=False,
                               resume=None, checkpoint=None):
    from faster_whisper import WhisperModel  # type: ignore

    model = model or "base"
    say = status or (lambda _msg: None)
    if progress:
        progress(None)
    wm = None
    if keep_model:
        with _KEPT_LOCK:
            wm = _KEPT_MODELS.get(model)
    if wm is None:
        if _model_is_cached(model):
            say(f"Loading the “{model}” speech model…")
        else:
            say(f"Downloading the “{model}” speech model. This only happens the first time.")
        wm = WhisperModel(model, device="auto", compute_type="int8")
        if keep_model:
            with _KEPT_LOCK:
                _KEPT_MODELS[model] = wm
    _cancelled(cancel)
    out = list(resume or [])
    start = out[-1].end if out else 0.0              # carry on after the last finished line
    say("Reading the audio…")
    audio = decode_audio_16k(path, cancel, start)
    if not len(audio):
        if out:
            return out                               # it had already reached the end
        raise TranscriptError("The file has no audio to transcribe.")
    total = duration or start + len(audio) / 16000
    if start:
        say(f"Continuing from {format_time(start, 0)}, where it stopped last time…")
        if progress and total:
            progress(min(start / total, 1.0))
    else:
        say("Transcribing… this runs on your computer and can take a while for long episodes.")
    segments, _info = wm.transcribe(audio, vad_filter=True)
    for seg in segments:
        if cancel is not None and cancel.is_set():
            if checkpoint:
                checkpoint(out, True)
            raise TranscriptError("Transcription cancelled.")
        out.append(Segment(start + float(seg.start), start + float(seg.end), seg.text.strip()))
        if checkpoint:
            checkpoint(out, False)
        if progress and total:
            progress(min((start + seg.end) / total, 1.0))
    return out


class ProgressSaver:
    """Saves speech-to-text progress for an episode now and then (and on demand, e.g. when the
    window closes), so an interrupted transcription can continue where it stopped.

    Pass it as transcribe(checkpoint=...). save_fn(segments) stores the segments.
    """

    EVERY = 20.0   # seconds between saves while it runs

    def __init__(self, save_fn):
        self._save_fn = save_fn
        self._latest: list[Segment] | None = None
        self._saved_len = 0
        self._last = time.monotonic()
        self._lock = threading.Lock()

    def __call__(self, segments: list[Segment], final: bool = False):
        self._latest = segments
        if final or time.monotonic() - self._last >= self.EVERY:
            self.save()

    def save(self):
        with self._lock:
            segs = list(self._latest or [])
            if segs and len(segs) != self._saved_len:
                self._save_fn(segs)
                self._saved_len = len(segs)
            self._last = time.monotonic()


def _transcribe_openai(path, model, progress):
    import whisper  # type: ignore

    if progress:
        progress(None)
    result = whisper.load_model(model or "base").transcribe(path)
    return [Segment(float(s["start"]), float(s["end"]), s["text"].strip()) for s in result.get("segments", [])]


def _transcribe_cpp(path, cpp_model, progress, cancel):
    if not cpp_model or not Path(cpp_model).expanduser().is_file():
        raise TranscriptError("whisper.cpp needs a model file (ggml-*.bin). Choose one in Preferences.")
    binary = next(shutil.which(b) for b in WHISPER_CPP_BINARIES if shutil.which(b))
    with tempfile.TemporaryDirectory(prefix="podsnip-stt-") as tmp:
        wav = Path(tmp) / "audio.wav"
        subprocess.run([FFMPEG, "-nostdin", "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", "16000",
                        "-c:a", "pcm_s16le", str(wav)], check=True)
        out_base = Path(tmp) / "out"
        proc = subprocess.Popen([binary, "-m", str(Path(cpp_model).expanduser()), "-f", str(wav), "-osrt",
                                 "-of", str(out_base), "-pp"], stdout=subprocess.DEVNULL,
                                stderr=subprocess.PIPE, text=True, errors="replace")
        for line in proc.stderr:
            if cancel is not None and cancel.is_set():
                proc.kill()
                raise TranscriptError("Transcription cancelled.")
            m = re.search(r"progress\s*=\s*(\d+)%", line)
            if m and progress:
                progress(int(m.group(1)) / 100)
        if proc.wait() != 0:
            raise TranscriptError("whisper.cpp failed.")
        return parse_srt((out_base.with_suffix(".srt")).read_text(errors="replace"))
