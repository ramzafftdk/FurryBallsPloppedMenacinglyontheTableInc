"""Look for a show's missing and deleted episodes in public archives.

Sources, all free and public:
  * old copies of the podcast's feed in the Wayback Machine: the real title, date and audio link of
    episodes that were later deleted (and proof that some numbers were never used at all);
  * the Internet Archive's audio collection (archive.org), which mirrors many podcasts;
  * audio files the Wayback Machine saved itself.

Nothing is offered unless it has been checked to be real, reachable audio. Requests go out one at a
time with pauses after errors, as archive.org asks of automated clients.
"""

from __future__ import annotations

import gzip
import json
import re
import threading
import time
import urllib.error
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date, timedelta
from difflib import SequenceMatcher

from . import feeds, missing

ARCHIVE = "https://archive.org"
WAYBACK = "https://web.archive.org"
INTERNET_ARCHIVE, WAYBACK_MACHINE = "Internet Archive", "Wayback Machine"
OLD_LINK = "Old feed link"                 # the publisher deleted the episode but still serves the file
FEED_LINK = "Podcast feed"                 # still in the feed; only the downloaded file was lost

MAX_SNAPSHOTS = 10       # old copies of one feed to read
MAX_EXTRAS = 150         # unnumbered deleted episodes checked per search
MAX_CAPTURES = 6         # saved copies of one audio file to try
MAX_BULK_ITEMS = 5       # archive items holding many episodes to look inside
SKIP_PROOF_DAYS = 45     # a feed copy this fresh that lists both neighbours shows a number was skipped
MIN_AUDIO_BYTES = 100_000
RETRY_WAITS = (3, 8, 20)

_MEDIA_EXT = re.compile(r"\.(mp3|m4a|m4b|mp4|m4v|aac|ogg|oga|opus|wav|flac|webm|mkv|mov)$", re.I)
_AUDIO_PREFERENCE = ("mp3", "m4a", "m4b", "ogg", "oga", "opus", "aac", "flac", "wav", "mp4", "m4v", "webm", "mkv", "mov")
_HOST = re.compile(r"^(?:[a-z0-9-]+\.)+[a-z]{2,}$", re.I)


class SourceError(Exception):
    """An archive didn't answer properly (as opposed to answering that it has nothing)."""


@dataclass
class Found:
    """A missing episode with working audio."""
    title: str
    pub_date: str
    media_url: str
    source: str
    page_url: str = ""                  # where a person can look at it
    guid: str = ""
    description: str = ""
    duration: float = 0
    media_type: str = ""
    media_size: int = 0
    number: int = 0
    season: int = 0
    gap_id: int = 0                     # the numbering gap it fills, if any
    episode_id: int = 0                 # the library episode it restores, if any
    sure: bool = True                   # False: plausible, but worth a look before adding


@dataclass
class Report:
    show: dict
    found: list[Found] = field(default_factory=list)
    skipped: list[dict] = field(default_factory=list)       # gaps whose number was probably never used
    unfound: list[dict] = field(default_factory=list)       # {"gap", "episode", "title", "pub_date"}
    problems: list[str] = field(default_factory=list)       # archives that didn't answer
    more_extras: int = 0                                    # deleted episodes left for another search


# --------------------------------------------------------------------------- helpers

def _norm(text: str) -> str:
    return " ".join(re.sub(r"[^\w]+", " ", (text or "").lower()).split())


def _day(value: str) -> date | None:
    try:
        return date.fromisoformat((value or "")[:10])
    except ValueError:
        return None


def core_url(url: str) -> str:
    """The audio file's own address, without tracking prefixes, scheme or query.

    https://www.podtrac.com/pts/redirect.mp3/pdst.fm/e/traffic.megaphone.fm/X.mp3?updated=1
    -> traffic.megaphone.fm/X.mp3
    """
    parts = urllib.parse.urlsplit(url or "")
    segments = [parts.netloc, *parts.path.lstrip("/").split("/")]
    start = 0
    for i, seg in enumerate(segments[:-1]):
        if _HOST.match(seg) and not _MEDIA_EXT.search(seg):
            start = i
    return "/".join(segments[start:])


def _series_words(key: str, show_title: str) -> frozenset[str]:
    """What tells a numbered series apart from the show's main one ("sunday special")."""
    if re.fullmatch(r"season \d+", key):                   # numbered by the feed, not by its titles
        return frozenset()
    return frozenset(missing.plain_series(key, show_title).split())


def number_of(title: str, show_title: str) -> tuple[frozenset[str], int] | None:
    parsed = missing.title_number(title)
    return (_series_words(parsed[0], show_title), parsed[2]) if parsed else None


class _Http:
    """Polite GETs: retries with pauses, stops when cancelled."""

    def __init__(self, cancel: threading.Event | None):
        self.cancel = cancel or threading.Event()

    def check(self):
        if self.cancel.is_set():
            raise feeds.Cancelled()

    def get(self, url: str, source: str, timeout: float = 90, max_bytes: int = 120_000_000) -> bytes:
        error: Exception | None = None
        for wait in (0, *RETRY_WAITS):
            if wait and self.cancel.wait(wait):
                break
            self.check()
            try:
                with feeds._open(url, timeout) as resp:
                    data = resp.read(max_bytes)
                return gzip.decompress(data) if data[:2] == b"\x1f\x8b" else data   # saved compressed
            except urllib.error.HTTPError as e:
                e.close()
                if e.code in (403, 404, 410):
                    return b""                             # it answered: there is nothing here
                error = e
            except Exception as e:  # noqa: BLE001 - network errors of all kinds
                error = e
        self.check()
        raise SourceError(source) from error

    def get_json(self, url: str, source: str) -> dict:
        data = self.get(url, source)
        try:
            value = json.loads(data) if data else {}
        except ValueError as e:                            # e.g. the "Temporarily Offline" page
            raise SourceError(source) from e
        return value if isinstance(value, dict) else {}

    def probe(self, url: str, timeout: float = 40) -> tuple[str, int] | None:
        """(media type, size) when the address really serves audio or video, else None."""
        self.check()
        try:
            with feeds._open(url, timeout, {"Range": "bytes=0-1023"}) as resp:
                kind = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
                span = re.search(r"/(\d+)$", resp.headers.get("Content-Range") or "")
                size = int(span.group(1)) if span else int(resp.headers.get("Content-Length") or 0)
                path = urllib.parse.urlsplit(resp.geturl()).path
        except urllib.error.HTTPError as e:
            e.close()
            return None
        except Exception:  # noqa: BLE001 - any failure means it can't be downloaded from here
            return None
        media = kind.startswith(("audio/", "video/")) or (
            kind in ("", "application/octet-stream", "binary/octet-stream", "application/ogg")
            and bool(_MEDIA_EXT.search(path)))
        return (kind, size) if media and size >= MIN_AUDIO_BYTES else None


# --------------------------------------------------------------------------- Wayback Machine

def _captures(http: _Http, url: str, prefix: bool = False, statuses: str = "200") -> list[tuple[str, str, str]]:
    """(timestamp, status, original address) of the saved copies of a page, oldest first."""
    query = [("url", url), ("output", "txt"), ("fl", "timestamp,statuscode,original"),
             ("filter", f"statuscode:{statuses}")]
    query += [("matchType", "prefix"), ("limit", "200")] if prefix else [("collapse", "digest")]
    text = http.get(f"{WAYBACK}/cdx/search/cdx?{urllib.parse.urlencode(query)}", WAYBACK_MACHINE).decode(errors="replace")
    rows = [line.split(" ", 2) for line in text.splitlines()]
    if any(len(r) != 3 or not r[0].isdigit() for r in rows):
        raise SourceError(WAYBACK_MACHINE)                 # an error page instead of a list
    return [(r[0], r[1], r[2]) for r in rows]


def _saved_audio(http: _Http, media_url: str) -> tuple[str, str, int] | None:
    """(address, media type, size) of a copy of the audio file the Wayback Machine saved."""
    core = core_url(media_url).split("?")[0]
    if "/" not in core:
        return None
    caps = _captures(http, core, prefix=True, statuses="(200|206|30[1278])")
    caps.sort(key=lambda c: (c[1][0] == "2", c[0]), reverse=True)      # files before redirects, newest first
    for ts, _status, original in caps[:MAX_CAPTURES]:
        url = f"{WAYBACK}/web/{ts}id_/{original}"
        got = http.probe(url)
        if got:
            return url, *got
    return None


class _OldFeeds:
    """Reads old copies of a show's feeds and remembers what they say about the missing episodes."""

    def __init__(self, http: _Http, show: dict, episodes: list[dict], gaps: list[dict]):
        self.http, self.show, self.gaps = http, show, gaps
        self.by_gap: dict[int, dict] = {}                  # gap id -> the episode as the old feed had it
        self.skipped: set[int] = set()
        self.extras: dict[str, dict] = {}                  # deleted episodes that no gap gives away
        self.copies = 0
        title = show["title"]
        self._guids = {e["guid"] for e in episodes if e.get("guid")}
        self._titles = {_norm(e["title"]) for e in episodes}
        self._files = {core_url(e["media_url"]).split("?")[0] for e in episodes if e.get("media_url")}
        self._numbers = {n for n in (number_of(e["title"], title) for e in episodes) if n}
        self._days: dict[date, list[dict]] = {}
        for e in episodes:
            if (d := _day(e.get("pub_date", ""))):
                self._days.setdefault(d, []).append(e)

    def read(self, feed_url: str, say) -> None:
        caps = _captures(self.http, feed_url)
        if not caps:
            return
        picks = self._pick(caps)
        read = 0
        while picks and read < MAX_SNAPSHOTS:
            gap, cap = picks.pop(0)
            if gap is not None and (gap["id"] in self.by_gap or gap["id"] in self.skipped):
                continue                                   # an earlier copy already settled it
            say(f"Reading the feed as it was on {cap[0][:4]}-{cap[0][4:6]}-{cap[0][6:8]}…")
            data = self.http.get(f"{WAYBACK}/web/{cap[0]}id_/{cap[2]}", WAYBACK_MACHINE, timeout=180)
            picks = [p for p in picks if p[1] != cap]
            read += 1
            try:
                old = feeds.parse_feed(data)["episodes"]
            except feeds.FeedError:
                continue                                   # a broken or cut-off copy
            self.copies += 1
            self._learn(old, _day(f"{cap[0][:4]}-{cap[0][4:6]}-{cap[0][6:8]}"))

    def _pick(self, caps):
        """Which copies to read: for each gap the first one made after it, then a spread over time."""
        picks = []
        for gap in self.gaps:
            after = _day(gap["newer"].get("pub_date", ""))
            if after:
                stamp = after.strftime("%Y%m%d")
                cap = next((c for c in caps if c[0][:8] > stamp), None)
                if cap:
                    picks.append((gap, cap))
        spread = min(4, len(caps))
        for i in range(spread):
            picks.append((None, caps[round(i * (len(caps) - 1) / max(1, spread - 1))]))
        return picks

    def _learn(self, old: list[dict], taken: date | None):
        title = self.show["title"]
        numbered: dict[tuple, list[dict]] = {}
        for ep in old:
            n = number_of(ep["title"], title)
            if n:
                numbered.setdefault(n, []).append(ep)
            if ep.get("number"):                           # numbered by the feed itself
                numbered.setdefault(("feed", ep.get("season") or 0, ep["number"]), []).append(ep)
        for gap in self.gaps:
            if gap["id"] in self.by_gap:
                continue
            hit = next((ep for key in gap_keys(gap, title, gap["number"]) for ep in numbered.get(key, [])
                        if in_window(gap, ep["pub_date"])), None)
            if hit:
                self.by_gap[gap["id"]] = hit
                self.skipped.discard(gap["id"])
                continue
            newer_day = _day(gap["newer"].get("pub_date", ""))
            fresh = taken and newer_day and timedelta(0) <= taken - newer_day <= timedelta(days=SKIP_PROOF_DAYS)
            if fresh and all(any(numbered.get(k) for k in gap_keys(gap, title, gap[side]))
                             for side in ("older_number", "newer_number")):
                self.skipped.add(gap["id"])
        in_gaps = {id(ep) for ep in self.by_gap.values()}
        for ep in old:
            if id(ep) not in in_gaps and ep["media_url"] and not self._known(ep):
                self.extras.setdefault(_norm(ep["title"]), ep)

    def _known(self, ep: dict) -> bool:
        """Is this old feed entry an episode the library has, perhaps under a newer title or id?"""
        if (ep["guid"] in self._guids or _norm(ep["title"]) in self._titles
                or core_url(ep["media_url"]).split("?")[0] in self._files):
            return True
        n = number_of(ep["title"], self.show["title"])
        if n:
            return n in self._numbers or any(_norm(g["title"]) == _norm(ep["title"]) for g in self.by_gap.values())
        d = _day(ep["pub_date"])
        if d is None:
            return True                                    # can't tell, so don't claim it's missing
        for off in range(-10, 11):
            for have in self._days.get(d + timedelta(days=off), []):
                if SequenceMatcher(None, _norm(have["title"]), _norm(ep["title"])).ratio() >= 0.8:
                    return True                            # the same episode, retitled
                a, b = float(have.get("duration") or 0), float(ep.get("duration") or 0)
                if abs(off) <= 1 and a and b and abs(a - b) <= max(5, 0.01 * b):
                    return True                            # same day, same length
        return False


def gap_keys(gap: dict, show_title: str, number: int) -> list[tuple]:
    """How an episode with this number in the gap's series is indexed."""
    season = re.fullmatch(r"season (\d+)", gap["series"])
    keys: list[tuple] = [("feed", int(season.group(1)), number)] if season else []
    return [*keys, (_series_words(gap["series"], show_title), number)]


def in_window(gap: dict, pub_date: str) -> bool:
    """Was it published between the gap's neighbours (give or take)?"""
    d = _day(pub_date)
    older, newer = _day(gap["older"].get("pub_date", "")), _day(gap["newer"].get("pub_date", ""))
    if d is None or older is None or newer is None:
        return False
    low, high = min(older, newer), max(older, newer)
    return low - timedelta(days=3) <= d <= high + timedelta(days=7)


# --------------------------------------------------------------------------- Internet Archive

class _Collection:
    """The Internet Archive's recordings of one show."""

    def __init__(self, http: _Http, show: dict):
        self.http, self.title = http, show["title"]
        words = re.sub(r'["\\]', " ", self.title).strip()
        query = (f'(creator:("{words}") OR title:("{words}")) AND mediatype:(audio OR movies) '
                 "AND NOT access-restricted-item:true")
        self.items, cursor = [], None
        while len(self.items) < 20_000:
            args = {"q": query, "fields": "identifier,title,date,creator,files_count", "count": "5000"}
            if cursor:
                args["cursor"] = cursor
            page = http.get_json(f"{ARCHIVE}/services/search/v1/scrape?{urllib.parse.urlencode(args)}", INTERNET_ARCHIVE)
            if "items" not in page:
                raise SourceError(INTERNET_ARCHIVE)
            self.items += page["items"]
            cursor = page.get("cursor")
            if not cursor:
                break
        self.by_number: dict[tuple, list[dict]] = {}
        self.by_title: dict[str, list[dict]] = {}
        for item in self.items:
            item["title"] = _text(item.get("title"))
            n = number_of(item["title"], self.title)
            if n:
                self.by_number.setdefault(n, []).append(item)
            self.by_title.setdefault(_norm(item["title"]), []).append(item)
        self._bulk: list[tuple[dict, dict]] | None = None

    def by_this_show(self, item: dict) -> bool:
        return _norm(self.title) == _norm(_text(item.get("creator")))

    def is_this_show(self, item: dict) -> bool:
        return self.by_this_show(item) or f" {_norm(self.title)} " in f" {_norm(item['title'])} "

    def for_gap(self, gap: dict) -> Found | None:
        items = [i for k in gap_keys(gap, self.title, gap["number"]) for i in self.by_number.get(k, [])
                 if self.is_this_show(i)]
        newer = _day(gap["newer"].get("pub_date", ""))
        items.sort(key=self.by_this_show, reverse=True)
        dated = [i for i in items if in_window(gap, _text(i.get("date")))]
        # Undated, or dated by when it was archived: right number and show, but worth a look.
        loose = [i for i in items if i not in dated and
                 ((d := _day(_text(i.get("date")))) is None or (newer is not None and d > newer))]
        for item in dated + loose:
            found = self.open(item)
            if found:
                found.sure = item in dated and self.by_this_show(item)
                return found
        return self._inside_bulk(gap)

    def for_title(self, title: str, pub_date: str) -> Found | None:
        day = _day(pub_date)
        for item in self.by_title.get(_norm(title), []):
            d = _day(_text(item.get("date")))
            if self.is_this_show(item) and (day is None or d is None or d >= day - timedelta(days=3)):
                found = self.open(item)
                if found:
                    return found
        return None

    def open(self, item: dict, file: dict | None = None) -> Found | None:
        """The item's recording, if it can be downloaded."""
        name = item["identifier"]
        if file is None:
            meta = self.http.get_json(f"{ARCHIVE}/metadata/{urllib.parse.quote(name)}", INTERNET_ARCHIVE)
            files = _recordings(meta)
            if not files:
                return None
            file = files[0]
            item = {**item, "description": _text(meta.get("metadata", {}).get("description"))}
        ext = file["name"].rsplit(".", 1)[-1].lower()
        return Found(
            title=item["title"], pub_date=_text(item.get("date"))[:10], source=INTERNET_ARCHIVE,
            media_url=f"{ARCHIVE}/download/{urllib.parse.quote(name)}/{urllib.parse.quote(file['name'])}",
            page_url=f"{ARCHIVE}/details/{urllib.parse.quote(name)}", guid=f"archive:{name}/{file['name']}",
            description=feeds.strip_html(item.get("description", "")), duration=_seconds(file.get("length")),
            media_type=("video/" if ext in ("mp4", "m4v", "webm", "mkv", "mov") else "audio/")
            + {"mp3": "mpeg", "m4a": "mp4", "m4b": "mp4", "m4v": "mp4"}.get(ext, ext),
            media_size=feeds._size(file.get("size")))

    def _inside_bulk(self, gap: dict) -> Found | None:
        """Some people upload a whole run of episodes as one item: look at its file names."""
        if self._bulk is None:
            self._bulk = []
            big = [i for i in self.items if feeds._int(_text(i.get("files_count"))) >= 20
                   and self.is_this_show(i) and not missing.title_number(i["title"])]
            big.sort(key=lambda i: feeds._int(_text(i.get("files_count"))), reverse=True)
            for item in big[:MAX_BULK_ITEMS]:
                meta = self.http.get_json(f"{ARCHIVE}/metadata/{urllib.parse.quote(item['identifier'])}", INTERNET_ARCHIVE)
                self._bulk += [(item, f) for f in _recordings(meta)]
        wanted = gap_keys(gap, self.title, gap["number"])
        for item, f in self._bulk:
            name = _text(f.get("title")) or re.sub(r"[_]+", " ", f["name"].rsplit("/", 1)[-1].rsplit(".", 1)[0])
            if number_of(name, self.title) in wanted:
                found = self.open({**item, "title": name, "date": ""}, f)
                if found:
                    found.sure = False
                    return found
        return None

    def soundcloud_feed(self) -> str:
        """Many shows had their feed on SoundCloud once. The archive's copies name the account, which
        gives that feed's address, and so the Wayback Machine's copies of it."""
        show = _norm(self.title)
        for item in self.items:
            m = re.fullmatch(r"soundcloud-(\d+)", item["identifier"])
            if m and _norm(_text(item.get("creator"))) == show:
                info = self.http.get_json(f"{ARCHIVE}/download/{item['identifier']}/{m.group(1)}.info.json",
                                          INTERNET_ARCHIVE)
                user = _text(info.get("uploader_id"))
                return f"feeds.soundcloud.com/users/soundcloud:users:{user}/sounds.rss" if user.isdigit() else ""
        return ""


def _text(value) -> str:
    """Archive fields are sometimes lists."""
    if isinstance(value, list):
        value = value[0] if value else ""
    return "" if value is None else str(value)


def _seconds(value) -> float:
    """"3014.99" or "50:14"."""
    return feeds.parse_duration(_text(value))


def _recordings(meta: dict) -> list[dict]:
    """The downloadable recordings in an archive item, best first (originals, then common formats)."""
    if meta.get("is_dark") or _text(meta.get("metadata", {}).get("access-restricted-item")) == "true":
        return []
    out = []
    for f in meta.get("files", []):
        ext = f.get("name", "").rsplit(".", 1)[-1].lower()
        if ext in _AUDIO_PREFERENCE and _text(f.get("private")) != "true" and \
                feeds._size(f.get("size")) >= MIN_AUDIO_BYTES:
            out.append((f.get("source") != "original", _AUDIO_PREFERENCE.index(ext), f["name"], f))
    return [f for *_key, f in sorted(out, key=lambda t: t[:3])]


# --------------------------------------------------------------------------- the search

def wanted(episodes: list[dict], gaps: list[dict]) -> tuple[list[dict], list[dict]]:
    """(numbering gaps, deleted or lost episodes without a copy on disk) worth searching for."""
    lost = [ep for ep in episodes if missing.needs_copy(ep)]
    return gaps, lost


def search(show: dict, episodes: list[dict], progress=None, cancel: threading.Event | None = None) -> Report:
    """Look for everything missing from a show. progress(text, fraction | None) runs on this thread."""
    http = _Http(cancel)
    report = Report(show)
    gaps, lost = wanted(episodes, missing.find_gaps(episodes))
    state = {"fraction": 0.0}

    def say(text, fraction=None):
        if fraction is not None:
            state["fraction"] = fraction
        if progress:
            progress(text, state["fraction"])

    def attempt(fn, *args):
        """Run one lookup; note an archive that doesn't answer instead of giving up on the rest."""
        try:
            return fn(*args)
        except SourceError as e:
            if str(e) not in report.problems:
                report.problems.append(str(e))
            return None

    say("Asking the Internet Archive about this podcast…", 0.02)
    collection = attempt(_Collection, http, show)
    old = _OldFeeds(http, show, episodes, gaps)
    say("Looking for old copies of the feed…", 0.1)
    attempt(old.read, show["feed_url"], say)
    if collection:
        say("Checking where the podcast used to be hosted…", 0.3)
        previous = attempt(collection.soundcloud_feed)
        if previous and previous not in show["feed_url"]:
            attempt(old.read, previous, say)

    # What to find audio for: (description from the old feed or library, gap, library episode)
    jobs: list[tuple[dict, dict | None, dict | None]] = []
    for gap in gaps:
        if gap["id"] in old.by_gap or gap["id"] not in old.skipped:
            jobs.append((old.by_gap.get(gap["id"]) or {}, gap, None))
    jobs += [(ep, None, ep) for ep in lost]
    extras = sorted(old.extras.values(), key=lambda e: e["pub_date"], reverse=True)
    report.more_extras = max(0, len(extras) - MAX_EXTRAS)
    jobs += [(ep, None, None) for ep in extras[:MAX_EXTRAS]]

    # The publisher may have dropped an episode from the feed but still serve its file.
    say("Checking which original links still work…", 0.45)
    with ThreadPoolExecutor(4) as pool:
        live = list(pool.map(lambda job: http.probe(job[0]["media_url"]) if job[0].get("media_url") else None, jobs))

    for i, ((info, gap, ep), alive) in enumerate(zip(jobs, live)):
        http.check()
        title = info.get("title") or (gap or {}).get("title", "")
        say(f"Looking for {title}  ({i + 1} of {len(jobs)})", 0.5 + 0.5 * i / len(jobs))
        found = None
        if alive:
            found = _from_feed(info, info["media_url"], *alive,
                               FEED_LINK if ep and not ep.get("removed_at") else OLD_LINK)
        if not found and collection:
            found = attempt(collection.for_gap, gap) if gap else None
            if not found and info.get("title"):
                found = attempt(collection.for_title, info["title"], info.get("pub_date", ""))
        if not found and info.get("media_url"):
            saved = attempt(_saved_audio, http, info["media_url"])
            if saved:
                found = _from_feed(info, *saved, WAYBACK_MACHINE)
        if found:
            if info.get("title"):                          # the feed's own words beat the archive's
                found.title, found.pub_date = info["title"], info["pub_date"]
                found.guid = info.get("guid") or found.guid
                found.description = info.get("description") or found.description
                found.duration = float(info.get("duration") or 0) or found.duration
                found.sure = True if gap and gap["id"] in old.by_gap else found.sure
            found.gap_id = gap["id"] if gap else 0
            found.episode_id = ep["id"] if ep else 0
            report.found.append(found)
        else:
            report.unfound.append({"gap": gap, "episode": ep, "title": title, "pub_date": info.get("pub_date", "")})
    found_gaps = {f.gap_id for f in report.found}
    report.skipped = [g for g in gaps if g["id"] in old.skipped and g["id"] not in old.by_gap
                      and g["id"] not in found_gaps]
    report.found.sort(key=lambda f: f.pub_date, reverse=True)
    say("Done", 1.0)
    return report


def _from_feed(info: dict, url: str, kind: str, size: int, source: str) -> Found:
    return Found(
        title=info["title"], pub_date=info.get("pub_date", ""), media_url=url, source=source,
        page_url=url.replace("id_/", "/", 1) if source == WAYBACK_MACHINE else "", guid=info.get("guid", ""),
        description=info.get("description", ""), duration=float(info.get("duration") or 0),
        media_type=kind if kind.startswith(("audio/", "video/")) else info.get("media_type", ""),
        media_size=size, number=int(info.get("number") or info.get("episode_number") or 0),
        season=int(info.get("season") or 0))


def web_search_url(show_title: str, title: str) -> str:
    """A web search for an episode, to open in the browser."""
    return "https://duckduckgo.com/?" + urllib.parse.urlencode({"q": f'"{show_title}" {title}'
                                                                if _norm(show_title) not in _norm(title) else title})
