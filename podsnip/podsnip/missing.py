"""Find episodes missing from a show: numbers skipped in its episode numbering.

Numbers come from the feed (<itunes:episode>) when it has them, otherwise from titles such as
"Ep. 209 - …", "#12: …" or "Sunday Special Ep. 64". A show can run several numbered series side by
side; each is checked on its own. A gap is only reported when the numbering is clearly a sequence:
enough numbered episodes, and only a small share of the range missing.
"""

from __future__ import annotations

import bisect
import os
import re
import zlib
from collections import defaultdict

MIN_NUMBERED = 10       # a series needs this many numbered episodes before its gaps are trusted
MAX_GAP_SHARE = 0.25    # ...and no more than this share of its number range missing

_NUMBER = re.compile(r"(?:#\s?|\b(?:ep|eps|episode|episodio|folge)\.?\s*)(\d{1,5})\b", re.I)
_SEPARATOR = re.compile(r"\s*(?:\||:|–|—|\s-\s|/)\s*")


def title_number(title: str) -> tuple[str, str, int] | None:
    """('series key', 'label as written, up to the number', number) for a numbered title, else None.

    "Ep. 209 - Protesters"                     -> ("", "Ep. ", 209)
    "Guest | The Show Sunday Special Ep. 64"   -> ("the show sunday special", "The Show Sunday Special Ep. ", 64)
    """
    m = _NUMBER.search(title or "")
    if not m:
        return None
    series = _SEPARATOR.split(title[:m.start()])[-1].strip()
    key = " ".join(re.sub(r"[^\w ]", "", series.lower()).split())
    marker = m.group(0)[:m.start(1) - m.start(0)]
    return key, (series + " " if series else "") + marker, int(m.group(1))


def plain_series(key: str, show_title: str) -> str:
    """The series without the show's own name, which titles don't always repeat:
    "the ben shapiro show sunday special" and "sunday special" are the same series."""
    own = set(re.sub(r"[^\w ]", "", (show_title or "").lower()).split()) | {"the", "show", "podcast"}
    return " ".join(w for w in key.split() if w not in own)


def _numbering(episodes: list[dict]) -> list[tuple[str, str, int, dict]]:
    """(series key, label, number, episode) for every numbered episode."""
    from_feed = [ep for ep in episodes if (ep.get("episode_number") or 0) > 0]
    out = []
    if len(from_feed) >= MIN_NUMBERED:
        seasons = {ep.get("season") or 0 for ep in from_feed}
        for ep in from_feed:
            season = ep.get("season") or 0
            parsed = title_number(ep["title"])
            if parsed and parsed[2] == ep["episode_number"] and len(seasons) == 1:
                label = parsed[1]                       # number it the way the titles do
            else:
                label = f"Season {season}, Episode " if len(seasons) > 1 else "Episode "
            out.append((f"season {season}", label, ep["episode_number"], ep))
        return out
    for ep in episodes:
        parsed = title_number(ep["title"])
        if parsed:
            out.append((plain_series(parsed[0], ep.get("show_title", "")), *parsed[1:], ep))
    return out


def gap_id(show_id: int, key: str, number: int) -> int:
    """A stable, negative id for a missing episode (real episodes have positive ids)."""
    return -(zlib.crc32(f"{show_id}|{key}|{number}".encode()) % 2_000_000_000) - 1


def find_gaps(episodes: list[dict]) -> list[dict]:
    """Missing-episode records for one show's episodes, newest numbers first within a series.

    Each record has "missing": True, a negative "id", a "title" such as "Ep. 210", the neighbouring
    episodes "older"/"newer", and "after_id": the older neighbour, which it sits just above in a
    newest-first list. It also carries the fields an episode row reads, with empty values.
    """
    series: dict[str, dict[int, tuple[str, dict]]] = defaultdict(dict)
    for key, label, number, ep in _numbering(episodes):
        series[key].setdefault(number, (label, ep))
    gaps = []
    for key, numbered in series.items():
        if len(numbered) < MIN_NUMBERED:
            continue
        have = sorted(numbered)
        missing = [n for n in range(have[0], have[-1] + 1) if n not in numbered]
        if not missing or len(missing) > MAX_GAP_SHARE * (have[-1] - have[0] + 1):
            continue
        for n in missing:
            i = bisect.bisect_left(have, n)
            older_label, older = numbered[have[i - 1]]
            _newer_label, newer = numbered[have[i]]
            gaps.append({
                "missing": True, "id": gap_id(older["show_id"], key, n), "number": n, "series": key,
                "title": f"{older_label}{n}", "label": older_label, "older_number": have[i - 1],
                "newer_number": have[i], "older": older, "newer": newer, "after_id": older["id"],
                "show_id": older["show_id"], "show_title": older.get("show_title", ""),
                "pub_date": older.get("pub_date", ""), "duration": 0, "has_video": 0, "file_path": "",
                "media_url": "", "has_transcript": 0, "clip_count": 0, "media_size": 0, "removed_at": "",
                "archive_source": "", "note": "", "known_title": "",
            })
    gaps.sort(key=lambda g: (g["pub_date"], g["number"]), reverse=True)
    return gaps


def gaps_by_show(episodes: list[dict]) -> list[dict]:
    """find_gaps for a list mixing several shows."""
    shows: dict[int, list[dict]] = defaultdict(list)
    for ep in episodes:
        shows[ep["show_id"]].append(ep)
    return [g for eps in shows.values() for g in find_gaps(eps)]


def interleave(episodes: list[dict], gaps: list[dict]) -> list[dict]:
    """Put each missing episode in its place in a newest-first list: just above its older neighbour."""
    above: dict[int, list[dict]] = defaultdict(list)
    for g in gaps:
        above[g["after_id"]].append(g)
    out = []
    for ep in episodes:
        out.extend(sorted(above.pop(ep["id"], []), key=lambda g: g["number"], reverse=True))
        out.append(ep)
    return out


def apply_notes(gaps: list[dict], notes: dict[int, dict]) -> list[dict]:
    """Add what an archive search learned (Library.gap_notes): "note" is "skipped" for a number the
    podcast probably never used or "unfound", and "known_title" the episode's title if it came up."""
    for g in gaps:
        note = notes.get(g["id"])
        if note:
            g["note"], g["known_title"] = note["status"], note["title"]
    return gaps


def count_missing(items: list[dict]) -> int:
    """How many of a missing_list are really missing (not numbers that were probably never used)."""
    return sum(1 for i in items if i.get("note") != "skipped")


def _file_lost(ep: dict) -> bool:
    return bool(ep.get("file_path")) and not os.path.exists(ep["file_path"])


def is_gone(ep: dict) -> bool:
    """An episode the publisher deleted from the feed, or a download whose file is gone. One that was
    found again in an archive no longer counts."""
    return (bool(ep.get("removed_at")) and not ep.get("archive_source")) or _file_lost(ep)


def needs_copy(ep: dict) -> bool:
    """Gone, and there's no copy of it on disk either."""
    return is_gone(ep) and (not ep.get("file_path") or _file_lost(ep))


def missing_list(episodes: list[dict], gaps: list[dict]) -> list[dict]:
    """Everything missing, newest first: numbering gaps, deleted episodes and lost downloads."""
    items = gaps + [ep for ep in episodes if is_gone(ep)]
    return sorted(items, key=lambda e: (e.get("pub_date") or "", e.get("number", 0)), reverse=True)
