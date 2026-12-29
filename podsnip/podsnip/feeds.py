"""RSS podcast feed parsing and HTTP downloads (standard library only)."""

from __future__ import annotations

import errno
import html
import mimetypes
import os
import re
import statistics
import threading
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path

from .util import VERSION, safe_filename, unique_path

USER_AGENT = f"Podsnip/{VERSION} (podcast catalog and clipper)"
MAX_FEED_BYTES = 60 * 1024 * 1024

# Preference order when a feed offers several transcript formats (timed formats only).
TRANSCRIPT_PREFERENCE = ["application/x-subrip", "application/srt", "text/srt", "text/vtt",
                         "application/json"]


class FeedError(Exception):
    pass


class Cancelled(Exception):
    pass


class DownloadError(FeedError):
    """transient: worth retrying later (network trouble, server busy); otherwise the file is gone."""

    def __init__(self, message: str, transient: bool):
        super().__init__(message)
        self.transient = transient
        self.disk_full = False


def _size(value) -> int:
    try:
        return max(0, int(str(value or "0").strip()))
    except ValueError:
        return 0


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _ns(tag: str) -> str:
    return tag[1:].split("}", 1)[0] if isinstance(tag, str) and tag.startswith("{") else ""


def strip_html(text: str) -> str:
    if not text:
        return ""
    text = re.sub(r"(?i)<br\s*/?>|</p>|</li>", "\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()


def parse_duration(value: str | None) -> float:
    if not value:
        return 0.0
    value = value.strip()
    try:
        if ":" in value:
            total = 0.0
            for part in value.split(":"):
                total = total * 60 + float(part)
            return total
        return float(value)
    except ValueError:
        return 0.0


def parse_date(value: str | None) -> str:
    if not value:
        return ""
    try:
        return parsedate_to_datetime(value.strip()).isoformat()
    except (TypeError, ValueError, IndexError):
        pass
    m = re.match(r"\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?)?", value.strip())
    return m.group(0) if m else ""


def _child_text(el: ET.Element, *names: str, ns_hint: str | None = None) -> str:
    """First child whose local name matches any of names (optionally in a namespace containing ns_hint)."""
    for name in names:
        for child in el:
            if _local(child.tag) == name and (ns_hint is None or ns_hint in _ns(child.tag)):
                if child.text and child.text.strip():
                    return child.text.strip()
    return ""


def _pick_transcript(item: ET.Element) -> tuple[str, str]:
    found = []
    for child in item:
        if _local(child.tag) == "transcript" and child.get("url"):
            mime = (child.get("type") or "").lower().strip()
            url = child.get("url")
            if not mime:
                ext = Path(urllib.parse.urlparse(url).path).suffix.lower()
                mime = {".srt": "application/x-subrip", ".vtt": "text/vtt", ".json": "application/json"}.get(ext, "")
            found.append((mime, url))
    for wanted in TRANSCRIPT_PREFERENCE:
        for mime, url in found:
            if mime == wanted:
                return url, mime
    return "", ""


def parse_feed(data: bytes) -> dict:
    try:
        root = ET.fromstring(data)
    except ET.ParseError as e:
        raise FeedError(f"This does not look like a podcast feed (XML error: {e})") from e

    channel = root.find("channel")
    if channel is None:
        if _local(root.tag) == "feed":
            return _parse_atom(root)
        raise FeedError("No <channel> found: this is not an RSS podcast feed.")

    image_url = ""
    for child in channel:
        if _local(child.tag) == "image":
            image_url = child.get("href") or _child_text(child, "url") or image_url
            if child.get("href"):
                break

    show = {
        "title": _child_text(channel, "title") or "Untitled podcast",
        "author": _child_text(channel, "author", ns_hint="itunes") or _child_text(channel, "managingEditor"),
        "description": strip_html(_child_text(channel, "summary", ns_hint="itunes")
                                  or _child_text(channel, "description")),
        "link": _child_text(channel, "link"),
        "image_url": image_url,
        "episodes": [],
    }

    for item in channel.findall("item"):
        enclosure = item.find("enclosure")
        media_url = enclosure.get("url", "") if enclosure is not None else ""
        media_type = (enclosure.get("type", "") if enclosure is not None else "").lower()
        media_size = _size(enclosure.get("length")) if enclosure is not None else 0
        if not media_url:
            for child in item:
                if _local(child.tag) == "content" and child.get("url") and "media" in _ns(child.tag):
                    media_url, media_type = child.get("url"), (child.get("type") or "").lower()
                    break
        if not media_type and media_url:
            media_type = mimetypes.guess_type(urllib.parse.urlparse(media_url).path)[0] or ""
        transcript_url, transcript_type = _pick_transcript(item)
        description = (_child_text(item, "encoded", ns_hint="content") or _child_text(item, "description")
                       or _child_text(item, "summary", ns_hint="itunes"))
        show["episodes"].append({
            "guid": _child_text(item, "guid") or media_url or _child_text(item, "title"),
            "title": strip_html(_child_text(item, "title")) or "Untitled episode",
            "description": strip_html(description),
            "pub_date": parse_date(_child_text(item, "pubDate")),
            "duration": parse_duration(_child_text(item, "duration", ns_hint="itunes")),
            "media_url": media_url,
            "media_type": media_type,
            "media_size": media_size,
            "transcript_url": transcript_url,
            "transcript_type": transcript_type,
            "number": _int(_child_text(item, "episode", ns_hint="itunes")
                           or _child_text(item, "episode", ns_hint="podcastindex")),
            "season": _int(_child_text(item, "season", ns_hint="itunes")
                           or _child_text(item, "season", ns_hint="podcastindex")),
        })
    return show


def _int(text: str) -> int:
    """Whole number from a feed field ("12", "12.0"), 0 if there isn't one."""
    try:
        return max(0, int(float(text)))
    except (TypeError, ValueError):
        return 0


def _parse_atom(root: ET.Element) -> dict:
    show = {"title": _child_text(root, "title") or "Untitled podcast", "author": "", "description":
            strip_html(_child_text(root, "subtitle")), "link": "", "image_url": _child_text(root, "logo", "icon"),
            "episodes": []}
    for entry in root:
        if _local(entry.tag) != "entry":
            continue
        media_url = media_type = ""
        media_size = 0
        for link in entry:
            if _local(link.tag) == "link" and link.get("rel") == "enclosure":
                media_url, media_type = link.get("href", ""), (link.get("type") or "").lower()
                media_size = _size(link.get("length"))
        show["episodes"].append({
            "guid": _child_text(entry, "id") or media_url, "title": _child_text(entry, "title") or "Untitled",
            "description": strip_html(_child_text(entry, "summary", "content")),
            "pub_date": parse_date(_child_text(entry, "published", "updated")), "duration": 0,
            "media_url": media_url, "media_type": media_type, "media_size": media_size,
            "transcript_url": "", "transcript_type": "",
        })
    return show


# --------------------------------------------------------------------------- HTTP

def _open(url: str, timeout: float = 30, headers: dict | None = None):
    scheme = urllib.parse.urlparse(url).scheme.lower()
    if scheme not in ("http", "https"):
        raise FeedError(f"Only http(s) URLs are supported, got {scheme or 'nothing'!r}.")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*", **(headers or {})})
    return urllib.request.urlopen(req, timeout=timeout)


def fetch_bytes(url: str, timeout: float = 30, max_bytes: int = MAX_FEED_BYTES) -> bytes:
    try:
        with _open(url, timeout) as resp:
            data = resp.read(max_bytes + 1)
    except FeedError:
        raise
    except Exception as e:  # urllib raises a zoo of exception types
        raise FeedError(f"Could not download {url}: {e}") from e
    if len(data) > max_bytes:
        raise FeedError("Response is too large.")
    return data


def fetch_feed(url: str) -> dict:
    url = url.strip()
    if "://" not in url:
        url = "https://" + url
    return parse_feed(fetch_bytes(url))


def partial_downloads(dest_dir: Path, base_name: str) -> list[Path]:
    """Unfinished downloads (".part" files) left for base_name, e.g. after Podsnip was closed."""
    stem = safe_filename(base_name, 100)
    try:
        return [p for p in Path(dest_dir).iterdir()
                if p.name.endswith(".part") and p.name[:-5].rsplit(".", 1)[0] == stem]
    except OSError:
        return []


def discard_partial(dest_dir: Path, base_name: str):
    for p in partial_downloads(dest_dir, base_name):
        p.unlink(missing_ok=True)


def _http_failure(url: str, e: Exception) -> DownloadError:
    if isinstance(e, urllib.error.HTTPError):
        transient = e.code in (408, 425, 429) or e.code >= 500
        return DownloadError(f"The server refused the download ({e.code} {e.reason}).", transient)
    reason = getattr(e, "reason", None) or e
    return DownloadError(f"Couldn't reach the server: {reason}", True)


def download_file(url: str, dest_dir: Path, base_name: str, progress=None,
                  cancel: threading.Event | None = None) -> Path:
    """Download url into dest_dir/base_name.<ext>. progress(fraction or None, bytes_done).

    Data goes to a ".part" file first. If one is already there (Podsnip was closed, or the
    connection dropped), the download continues from where it stopped when the server allows
    it. On any failure or cancel the ".part" file is kept so a later call can resume; use
    discard_partial() to throw it away.
    """
    dest_dir.mkdir(parents=True, exist_ok=True)
    existing = max(partial_downloads(dest_dir, base_name), key=lambda p: p.stat().st_size, default=None)
    offset = existing.stat().st_size if existing else 0
    try:
        resp = _open(url, timeout=60, headers={"Range": f"bytes={offset}-"} if offset else None)
    except urllib.error.HTTPError as e:
        e.close()
        if e.code == 416 and existing:                 # the partial file is unusable; start over
            existing.unlink(missing_ok=True)
            return download_file(url, dest_dir, base_name, progress, cancel)
        raise _http_failure(url, e) from e
    except FeedError:
        raise
    except Exception as e:  # noqa: BLE001 - network errors of all kinds
        raise _http_failure(url, e) from e
    with resp:
        ext = Path(urllib.parse.urlparse(resp.geturl()).path).suffix.lower()
        if not re.fullmatch(r"\.[a-z0-9]{2,5}", ext or ""):
            ctype = (resp.headers.get("Content-Type") or "").split(";")[0].strip()
            ext = mimetypes.guess_extension(ctype) or ".bin"
        final = dest_dir / (safe_filename(base_name, 100) + ext)
        part = final.with_name(final.name + ".part")
        resumed = offset > 0 and resp.status == 206 and \
            (resp.headers.get("Content-Range") or "").startswith(f"bytes {offset}-")
        if existing and (not resumed or existing != part):
            if resumed:
                existing.replace(part)                 # same data, the server just named it differently
            else:
                existing.unlink(missing_ok=True)       # server ignored the range: start from scratch
        done = offset if resumed else 0
        length = int(resp.headers.get("Content-Length") or 0)
        total = done + length if length else 0
        try:
            with open(part, "ab" if resumed else "wb") as fh:
                while True:
                    if cancel is not None and cancel.is_set():
                        raise Cancelled()
                    chunk = resp.read(256 * 1024)
                    if not chunk:
                        break
                    fh.write(chunk)
                    done += len(chunk)
                    if progress:
                        progress(done / total if total else None, done)
        except (Cancelled, DownloadError):
            raise
        except OSError as e:
            if e.errno == errno.ENOSPC:
                err = DownloadError("The disk is full.", True)
                err.disk_full = True
                raise err from e
            raise DownloadError(f"The connection dropped: {e}", True) from e
        except Exception as e:  # noqa: BLE001 - connection dropped mid-way; keep the part to resume
            raise DownloadError(f"The connection dropped: {e}", True) from e
    if total and done < total:
        raise DownloadError("The connection dropped before the download finished.", True)
    final = unique_path(final)
    part.replace(final)
    return final


# --------------------------------------------------------------------------- size estimates

TYPICAL_AUDIO_BYTES_PER_SEC = 16_000        # 128 kbit/s, the most common podcast bitrate
TYPICAL_VIDEO_BYTES_PER_SEC = 250_000       # ~2 Mbit/s
MIN_TRUSTED_SIZE = 100_000                  # feeds often put 0, 1 or other junk in "length"


def estimate_download_size(to_download: list[dict], reference: list[dict]) -> tuple[int, int]:
    """Estimate bytes on disk for to_download episodes. Returns (total_bytes, how_many_estimated).

    Uses each episode's size from the feed when it looks real. Otherwise it scales the episode's
    duration by the bitrate seen in reference episodes (same show; downloaded files count too),
    falling back to typical podcast bitrates.
    """
    rates, sizes = [], []
    for ep in reference:
        size = ep.get("media_size") or 0
        path = ep.get("file_path") or ""
        if path:
            try:
                size = os.path.getsize(path)
            except OSError:
                pass
        if size >= MIN_TRUSTED_SIZE:
            sizes.append(size)
            if (ep.get("duration") or 0) > 60:
                rates.append(size / ep["duration"])
    rate = statistics.median(rates) if rates else None
    typical_size = statistics.median(sizes) if sizes else None
    total = estimated = 0
    for ep in to_download:
        size = ep.get("media_size") or 0
        if size >= MIN_TRUSTED_SIZE:
            total += size
            continue
        estimated += 1
        duration = ep.get("duration") or 0
        video = (ep.get("media_type") or "").startswith("video")
        if duration and rate:
            total += int(duration * rate)
        elif typical_size:
            total += int(typical_size)
        else:
            per_sec = TYPICAL_VIDEO_BYTES_PER_SEC if video else TYPICAL_AUDIO_BYTES_PER_SEC
            total += int((duration or 3600) * per_sec)
    return total, estimated
