"""SQLite catalog of shows, episodes, transcripts and clips."""

from __future__ import annotations

import json
import re
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS shows (
    id             INTEGER PRIMARY KEY,
    title          TEXT NOT NULL,
    author         TEXT NOT NULL DEFAULT '',
    description    TEXT NOT NULL DEFAULT '',
    feed_url       TEXT UNIQUE,
    image_url      TEXT NOT NULL DEFAULT '',
    link           TEXT NOT NULL DEFAULT '',
    last_refreshed TEXT,
    created_at     TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS episodes (
    id              INTEGER PRIMARY KEY,
    show_id         INTEGER NOT NULL REFERENCES shows(id) ON DELETE CASCADE,
    guid            TEXT NOT NULL,
    title           TEXT NOT NULL,
    description     TEXT NOT NULL DEFAULT '',
    pub_date        TEXT NOT NULL DEFAULT '',
    duration        REAL NOT NULL DEFAULT 0,
    media_url       TEXT NOT NULL DEFAULT '',
    media_type      TEXT NOT NULL DEFAULT '',
    media_size      INTEGER NOT NULL DEFAULT 0,
    file_path       TEXT NOT NULL DEFAULT '',
    has_video       INTEGER NOT NULL DEFAULT 0,
    transcript_url  TEXT NOT NULL DEFAULT '',
    transcript_type TEXT NOT NULL DEFAULT '',
    notes           TEXT NOT NULL DEFAULT '',
    downloaded_at   TEXT NOT NULL DEFAULT '',
    episode_number  INTEGER NOT NULL DEFAULT 0,
    season          INTEGER NOT NULL DEFAULT 0,
    removed_at      TEXT NOT NULL DEFAULT '',
    archive_source  TEXT NOT NULL DEFAULT '',   -- where it was found again after leaving the feed
    archive_page    TEXT NOT NULL DEFAULT '',
    created_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (show_id, guid)
);
CREATE INDEX IF NOT EXISTS episodes_show ON episodes(show_id, pub_date);

CREATE TABLE IF NOT EXISTS segments (
    id         INTEGER PRIMARY KEY,
    episode_id INTEGER NOT NULL REFERENCES episodes(id) ON DELETE CASCADE,
    start      REAL NOT NULL,
    "end"      REAL NOT NULL,
    speaker    TEXT NOT NULL DEFAULT '',
    text       TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS segments_episode ON segments(episode_id, start);

CREATE VIRTUAL TABLE IF NOT EXISTS segments_fts USING fts5(
    text, content='segments', content_rowid='id', tokenize='unicode61 remove_diacritics 2'
);
CREATE TRIGGER IF NOT EXISTS segments_ai AFTER INSERT ON segments BEGIN
    INSERT INTO segments_fts(rowid, text) VALUES (new.id, new.text);
END;
CREATE TRIGGER IF NOT EXISTS segments_ad AFTER DELETE ON segments BEGIN
    INSERT INTO segments_fts(segments_fts, rowid, text) VALUES ('delete', old.id, old.text);
END;
CREATE TRIGGER IF NOT EXISTS segments_au AFTER UPDATE ON segments BEGIN
    INSERT INTO segments_fts(segments_fts, rowid, text) VALUES ('delete', old.id, old.text);
    INSERT INTO segments_fts(rowid, text) VALUES (new.id, new.text);
END;

CREATE TABLE IF NOT EXISTS clips (
    id          INTEGER PRIMARY KEY,
    episode_id  INTEGER REFERENCES episodes(id) ON DELETE SET NULL,
    title       TEXT NOT NULL DEFAULT '',
    start       REAL NOT NULL,
    "end"       REAL NOT NULL,
    preset      TEXT NOT NULL DEFAULT '',
    options     TEXT NOT NULL DEFAULT '{}',
    output_path TEXT NOT NULL DEFAULT '',
    notes       TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS clips_episode ON clips(episode_id);

-- Downloads waiting or in progress; kept across restarts so they resume.
CREATE TABLE IF NOT EXISTS download_queue (
    episode_id INTEGER PRIMARY KEY REFERENCES episodes(id) ON DELETE CASCADE,
    seq        INTEGER NOT NULL,
    priority   INTEGER NOT NULL DEFAULT 0,   -- 1 = asked for on its own: goes before bulk downloads
    queued_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- What an archive search learned about numbers missing from a show (see missing.gap_id).
CREATE TABLE IF NOT EXISTS gap_notes (
    gap_id     INTEGER PRIMARY KEY,
    show_id    INTEGER NOT NULL REFERENCES shows(id) ON DELETE CASCADE,
    status     TEXT NOT NULL,                    -- skipped (probably never published) | unfound
    title      TEXT NOT NULL DEFAULT '',
    checked_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Episodes waiting for Transcribe All; kept across restarts so the batch resumes.
CREATE TABLE IF NOT EXISTS transcribe_queue (
    episode_id INTEGER PRIMARY KEY REFERENCES episodes(id) ON DELETE CASCADE,
    seq        INTEGER NOT NULL,
    queued_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Speech-to-text progress on an episode, so an interrupted transcription continues where it
-- stopped. segments is JSON [[start, end, text], ...]; it only counts for the same model and file.
CREATE TABLE IF NOT EXISTS partial_transcripts (
    episode_id INTEGER PRIMARY KEY REFERENCES episodes(id) ON DELETE CASCADE,
    model      TEXT NOT NULL,
    file_size  INTEGER NOT NULL,
    upto       REAL NOT NULL,
    segments   TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""

SHOW_FIELDS = {"title", "author", "description", "feed_url", "image_url", "link", "last_refreshed"}
EPISODE_FIELDS = {"title", "description", "pub_date", "duration", "media_url", "media_type", "file_path",
                  "has_video", "transcript_url", "transcript_type", "notes", "show_id", "downloaded_at",
                  "media_size", "episode_number", "season", "removed_at", "archive_source", "archive_page"}
CLIP_FIELDS = {"title", "start", "end", "preset", "options", "output_path", "notes", "episode_id"}


def fts_query(text: str) -> str | None:
    """Turn free text into a safe FTS5 query: every word must appear, last word is a prefix."""
    words = re.findall(r"[\w']+", text or "", re.UNICODE)
    words = [w.strip("'") for w in words if w.strip("'")]
    if not words:
        return None
    parts = ['"%s"' % w.replace('"', '""') for w in words]
    parts[-1] += "*"
    return " ".join(parts)


def _set_clause(fields: dict, allowed: set) -> tuple[str, list]:
    bad = set(fields) - allowed
    if bad:
        raise ValueError(f"unknown fields: {sorted(bad)}")
    cols = ", ".join(f'"{k}" = ?' for k in fields)
    return cols, list(fields.values())


class Library:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        if str(path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self.conn = sqlite3.connect(str(path), check_same_thread=False, timeout=10)
        self.conn.row_factory = sqlite3.Row
        with self._lock:
            if str(path) != ":memory:":
                self.conn.execute("PRAGMA journal_mode = WAL")
            self.conn.executescript(SCHEMA)
            self.conn.execute("PRAGMA foreign_keys = ON")
            self._migrate()

    def _migrate(self):
        """Bring databases created by older versions up to date."""
        cols = {r[1] for r in self.conn.execute("PRAGMA table_info(episodes)")}
        for name, decl in (("downloaded_at", "TEXT NOT NULL DEFAULT ''"),
                           ("media_size", "INTEGER NOT NULL DEFAULT 0"),
                           ("episode_number", "INTEGER NOT NULL DEFAULT 0"),
                           ("season", "INTEGER NOT NULL DEFAULT 0"),
                           ("removed_at", "TEXT NOT NULL DEFAULT ''"),
                           ("archive_source", "TEXT NOT NULL DEFAULT ''"),
                           ("archive_page", "TEXT NOT NULL DEFAULT ''")):
            if name not in cols:
                with self.conn:
                    self.conn.execute(f"ALTER TABLE episodes ADD COLUMN {name} {decl}")

    # ------------------------------------------------------------------ helpers
    def _all(self, sql: str, args=()) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self.conn.execute(sql, args).fetchall()]

    def _one(self, sql: str, args=()) -> dict | None:
        with self._lock:
            row = self.conn.execute(sql, args).fetchone()
            return dict(row) if row else None

    def _write(self, sql: str, args=()) -> int:
        with self._lock, self.conn:
            cur = self.conn.execute(sql, args)
            return cur.lastrowid

    def close(self):
        with self._lock:
            self.conn.close()

    # ------------------------------------------------------------------ shows
    def add_show(self, title: str, feed_url: str | None = None, **fields) -> int:
        fields = {k: v for k, v in fields.items() if v is not None}
        _set_clause(fields, SHOW_FIELDS)
        cols = ["title", "feed_url", *fields]
        vals = [title, feed_url, *fields.values()]
        sql = f"INSERT INTO shows ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})"
        return self._write(sql, vals)

    def update_show(self, show_id: int, **fields):
        if fields:
            cols, vals = _set_clause(fields, SHOW_FIELDS)
            self._write(f"UPDATE shows SET {cols} WHERE id = ?", [*vals, show_id])

    def get_show(self, show_id: int) -> dict | None:
        return self._one("SELECT * FROM shows WHERE id = ?", (show_id,))

    def find_show(self, *, feed_url: str | None = None, title: str | None = None) -> dict | None:
        if feed_url:
            return self._one("SELECT * FROM shows WHERE feed_url = ?", (feed_url,))
        if title:
            return self._one("SELECT * FROM shows WHERE feed_url IS NULL AND title = ? COLLATE NOCASE", (title,))
        return None

    def get_or_create_local_show(self, title: str) -> int:
        show = self.find_show(title=title)
        return show["id"] if show else self.add_show(title)

    def list_shows(self) -> list[dict]:
        return self._all("""
            SELECT s.*, COUNT(e.id) AS episode_count,
                   COALESCE(SUM(e.file_path != ''), 0) AS local_count
            FROM shows s LEFT JOIN episodes e ON e.show_id = s.id
            GROUP BY s.id ORDER BY s.title COLLATE NOCASE""")

    def delete_show(self, show_id: int) -> list[str]:
        """Delete a show and its episodes. Returns file paths that were attached (files are kept)."""
        paths = [r["file_path"] for r in self._all(
            "SELECT file_path FROM episodes WHERE show_id = ? AND file_path != ''", (show_id,))]
        self._write("DELETE FROM shows WHERE id = ?", (show_id,))
        return paths

    # ------------------------------------------------------------------ episodes
    _EPISODE_SELECT = """
        SELECT e.*, s.title AS show_title, s.image_url AS show_image_url, s.feed_url AS show_feed_url,
               (SELECT COUNT(*) FROM clips c WHERE c.episode_id = e.id) AS clip_count,
               EXISTS (SELECT 1 FROM segments g WHERE g.episode_id = e.id) AS has_transcript
        FROM episodes e JOIN shows s ON s.id = e.show_id"""

    def upsert_feed_episode(self, show_id: int, ep: dict) -> tuple[int, bool]:
        """Insert or refresh an episode coming from an RSS feed. Local fields are preserved."""
        with self._lock, self.conn:
            return self._upsert(show_id, ep)

    def sync_feed(self, show_id: int, episodes: list[dict]) -> int:
        """Upsert all feed episodes in one transaction. Returns how many were new."""
        return self.sync_feed_counts(show_id, episodes)[0]

    def sync_feed_counts(self, show_id: int, episodes: list[dict]) -> tuple[int, int]:
        """Upsert all feed episodes, and mark the show's episodes the feed no longer lists as deleted
        from it. Returns (new episodes, newly deleted episodes).

        Many feeds only list their latest episodes, so an episode older than the oldest one the feed
        lists isn't counted as deleted: it has just aged out of the feed."""
        new = removed = 0
        dates = [ep["pub_date"] for ep in episodes if ep.get("pub_date")]
        listed = {self._guid(ep) for ep in episodes}
        with self._lock, self.conn:
            known = self.conn.execute(
                "SELECT id, guid FROM episodes WHERE show_id = ? AND removed_at = '' AND media_url != '' "
                "AND pub_date >= ?", (show_id, min(dates))).fetchall() if dates else []
            for ep in episodes:
                new += self._upsert(show_id, ep)[1]
            gone = [r["id"] for r in known if r["guid"] not in listed]
            # Most of the feed vanishing at once is a feed that changed its episode ids, not deletions.
            if gone and len(gone) < len(known) and len(gone) <= max(5, len(known) // 2):
                now = datetime.now().isoformat(timespec="seconds")
                self.conn.executemany("UPDATE episodes SET removed_at = ? WHERE id = ?", [(now, i) for i in gone])
                removed = len(gone)
        return new, removed

    @staticmethod
    def _guid(ep: dict) -> str:
        return ep.get("guid") or ep.get("media_url") or ep["title"]

    def _upsert(self, show_id: int, ep: dict) -> tuple[int, bool]:
        guid = self._guid(ep)
        row = self.conn.execute("SELECT id, file_path FROM episodes WHERE show_id = ? AND guid = ?",
                                (show_id, guid)).fetchone()
        if row is None:                                 # back in the feed after it was found in an archive?
            row = self.conn.execute(
                "SELECT id, file_path FROM episodes WHERE show_id = ? AND guid LIKE 'archive:%' AND title = ?",
                (show_id, ep.get("title") or "")).fetchone()
            if row:
                self.conn.execute("UPDATE episodes SET guid = ? WHERE id = ?", (guid, row["id"]))
        values = {
            "title": ep.get("title") or "Untitled episode",
            "description": ep.get("description", ""),
            "pub_date": ep.get("pub_date", ""),
            "media_url": ep.get("media_url", ""),
            "media_type": ep.get("media_type", ""),
            "media_size": int(ep.get("media_size") or 0),
            "transcript_url": ep.get("transcript_url", ""),
            "transcript_type": ep.get("transcript_type", ""),
            "episode_number": int(ep.get("number") or 0),
            "season": int(ep.get("season") or 0),
            "removed_at": "",                           # it's in the feed (again)
            "archive_source": "",
            "archive_page": "",
        }
        if row is None:
            values["duration"] = float(ep.get("duration") or 0)
            values["has_video"] = int(ep.get("media_type", "").startswith("video"))
            cols = ["show_id", "guid", *values]
            cur = self.conn.execute(
                f"INSERT INTO episodes ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                [show_id, guid, *values.values()])
            return cur.lastrowid, True
        if not row["file_path"] and ep.get("duration"):
            values["duration"] = float(ep["duration"])
        cols, vals = _set_clause(values, EPISODE_FIELDS)
        self.conn.execute(f"UPDATE episodes SET {cols} WHERE id = ?", [*vals, row["id"]])
        return row["id"], False

    def add_local_episode(self, show_id: int, title: str, file_path: str, duration: float = 0,
                          has_video: bool = False, pub_date: str = "", description: str = "") -> int:
        guid = "file:" + str(file_path)
        existing = self._one("SELECT id FROM episodes WHERE show_id = ? AND guid = ?", (show_id, guid))
        if existing:
            return existing["id"]
        return self._write(
            """INSERT INTO episodes (show_id, guid, title, description, pub_date, duration, file_path, has_video)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (show_id, guid, title, description, pub_date, float(duration or 0), str(file_path), int(has_video)))

    def add_found_episodes(self, show_id: int, found) -> list[int]:
        """Add episodes found in archives (archives.Found), or point the library's own deleted or lost
        episodes at them. Returns their episode ids."""
        ids = []
        now = datetime.now().isoformat(timespec="seconds")
        with self._lock, self.conn:
            for f in found:
                source = {"media_url": f.media_url, "media_type": f.media_type, "media_size": int(f.media_size or 0)}
                row = None
                if f.episode_id:
                    row = self.conn.execute("SELECT id, removed_at FROM episodes WHERE id = ? AND show_id = ?",
                                            (f.episode_id, show_id)).fetchone()
                elif f.guid:
                    row = self.conn.execute("SELECT id, removed_at FROM episodes WHERE show_id = ? AND guid = ?",
                                            (show_id, f.guid)).fetchone()
                if row:
                    if row["removed_at"]:               # else it's still in the feed: only the file was lost
                        source.update(archive_source=f.source, archive_page=f.page_url)
                    cols, vals = _set_clause(source, EPISODE_FIELDS)
                    self.conn.execute(f"UPDATE episodes SET {cols} WHERE id = ?", [*vals, row["id"]])
                    ids.append(row["id"])
                    continue
                values = {"show_id": show_id, "guid": f.guid or "archive:" + f.media_url, "title": f.title,
                          "description": f.description, "pub_date": f.pub_date, "duration": float(f.duration or 0),
                          "has_video": int(f.media_type.startswith("video")), "episode_number": int(f.number or 0),
                          "season": int(f.season or 0), "removed_at": now, "archive_source": f.source,
                          "archive_page": f.page_url, **source}
                cur = self.conn.execute(
                    f"INSERT INTO episodes ({', '.join(values)}) VALUES ({', '.join('?' * len(values))})",
                    list(values.values()))
                ids.append(cur.lastrowid)
        return ids

    def set_gap_notes(self, show_id: int, notes: list[tuple[int, str, str]]):
        """Remember (gap id, "skipped" or "unfound", title if known) from an archive search."""
        with self._lock, self.conn:
            self.conn.executemany(
                """INSERT INTO gap_notes (gap_id, show_id, status, title) VALUES (?, ?, ?, ?)
                   ON CONFLICT(gap_id) DO UPDATE SET status = excluded.status, checked_at = CURRENT_TIMESTAMP,
                       title = CASE WHEN excluded.title != '' THEN excluded.title ELSE title END""",
                [(gid, show_id, status, title) for gid, status, title in notes])

    def gap_notes(self, show_id: int | None = None) -> dict[int, dict]:
        rows = self._all("SELECT * FROM gap_notes" + (" WHERE show_id = ?" if show_id is not None else ""),
                         (show_id,) if show_id is not None else ())
        return {r["gap_id"]: r for r in rows}

    def find_episode_by_file(self, file_path: str) -> dict | None:
        return self._one(self._EPISODE_SELECT + " WHERE e.file_path = ?", (str(file_path),))

    def get_episode(self, episode_id: int) -> dict | None:
        return self._one(self._EPISODE_SELECT + " WHERE e.id = ?", (episode_id,))

    def list_episodes(self, show_id: int | None = None, text: str | None = None,
                      limit: int | None = None, downloaded: bool | None = None,
                      recent_downloads_first: bool = False) -> list[dict]:
        """downloaded=True: only episodes with a file on disk; False: only ones without."""
        where, args = [], []
        if show_id is not None:
            where.append("e.show_id = ?")
            args.append(show_id)
        if downloaded is not None:
            where.append("e.file_path != ''" if downloaded else "e.file_path = ''")
        if text:
            like = f"%{text}%"
            where.append("(e.title LIKE ? OR e.description LIKE ? OR s.title LIKE ? OR e.notes LIKE ?)")
            args += [like, like, like, like]
        sql = self._EPISODE_SELECT
        if where:
            sql += " WHERE " + " AND ".join(where)
        if recent_downloads_first:
            sql += " ORDER BY COALESCE(NULLIF(e.downloaded_at, ''), e.created_at) DESC, e.id DESC"
        else:
            sql += " ORDER BY e.pub_date DESC, e.id DESC"
        if limit:
            sql += f" LIMIT {int(limit)}"
        return self._all(sql, args)

    def update_episode(self, episode_id: int, **fields):
        if fields:
            cols, vals = _set_clause(fields, EPISODE_FIELDS)
            self._write(f"UPDATE episodes SET {cols} WHERE id = ?", [*vals, episode_id])

    def delete_episode(self, episode_id: int):
        self._write("DELETE FROM episodes WHERE id = ?", (episode_id,))

    # ------------------------------------------------------------------ transcripts
    def set_segments(self, episode_id: int, segments) -> int:
        rows = [(episode_id, float(s.start), float(s.end), s.speaker or "", s.text.strip())
                for s in segments if s.text.strip()]
        with self._lock, self.conn:
            self.conn.execute("DELETE FROM segments WHERE episode_id = ?", (episode_id,))
            self.conn.executemany(
                'INSERT INTO segments (episode_id, start, "end", speaker, text) VALUES (?, ?, ?, ?, ?)', rows)
            self.conn.execute("DELETE FROM partial_transcripts WHERE episode_id = ?", (episode_id,))
        return len(rows)

    def get_segments(self, episode_id: int) -> list[dict]:
        return self._all('SELECT id, start, "end", speaker, text FROM segments WHERE episode_id = ? ORDER BY start',
                         (episode_id,))

    def clear_segments(self, episode_id: int):
        self._write("DELETE FROM segments WHERE episode_id = ?", (episode_id,))

    @staticmethod
    def _segment_filter(q: str, episode_id: int | None, show_id: int | None,
                        downloaded: bool | None) -> tuple[str, list]:
        where, args = ["segments_fts MATCH ?"], [q]
        if episode_id is not None:
            where.append("g.episode_id = ?")
            args.append(episode_id)
        if show_id is not None:
            where.append("e.show_id = ?")
            args.append(show_id)
        if downloaded is not None:
            where.append("e.file_path != ''" if downloaded else "e.file_path = ''")
        return " AND ".join(where), args

    def search_segments(self, text: str, episode_id: int | None = None, limit: int | None = 200,
                        offset: int = 0, show_id: int | None = None,
                        downloaded: bool | None = None) -> list[dict]:
        """Transcript lines matching text, best match first. Page with limit/offset (order is stable)."""
        q = fts_query(text)
        if not q:
            return []
        where, args = self._segment_filter(q, episode_id, show_id, downloaded)
        sql = f"""
            SELECT g.id, g.episode_id, g.start, g."end", g.speaker, g.text,
                   snippet(segments_fts, 0, char(2), char(3), '…', 24) AS snippet,
                   e.title AS episode_title, s.title AS show_title, e.file_path
            FROM segments_fts f
            JOIN segments g ON g.id = f.rowid
            JOIN episodes e ON e.id = g.episode_id
            JOIN shows s ON s.id = e.show_id
            WHERE {where}
            ORDER BY f.rank, g.id"""
        if limit is not None:
            sql += " LIMIT ? OFFSET ?"
            args += [int(limit), max(0, int(offset))]
        try:
            return self._all(sql, args)
        except sqlite3.OperationalError:
            return []

    def count_segments(self, text: str, episode_id: int | None = None, show_id: int | None = None,
                       downloaded: bool | None = None) -> int:
        """How many transcript lines search_segments() would return in total."""
        q = fts_query(text)
        if not q:
            return 0
        where, args = self._segment_filter(q, episode_id, show_id, downloaded)
        sql = f"""SELECT COUNT(*) AS n FROM segments_fts f
                  JOIN segments g ON g.id = f.rowid
                  JOIN episodes e ON e.id = g.episode_id
                  WHERE {where}"""
        try:
            return self._one(sql, args)["n"]
        except sqlite3.OperationalError:
            return 0

    # ------------------------------------------------------------------ clips
    def add_clip(self, episode_id: int | None, title: str, start: float, end: float, preset: str = "",
                 options: dict | None = None, output_path: str = "", notes: str = "") -> int:
        return self._write(
            'INSERT INTO clips (episode_id, title, start, "end", preset, options, output_path, notes) '
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (episode_id, title, float(start), float(end), preset, json.dumps(options or {}), output_path, notes))

    def update_clip(self, clip_id: int, **fields):
        if "options" in fields and not isinstance(fields["options"], str):
            fields["options"] = json.dumps(fields["options"])
        if fields:
            cols, vals = _set_clause(fields, CLIP_FIELDS)
            self._write(f"UPDATE clips SET {cols} WHERE id = ?", [*vals, clip_id])

    def get_clip(self, clip_id: int) -> dict | None:
        return self._one(self._CLIP_SELECT + " WHERE c.id = ?", (clip_id,))

    _CLIP_SELECT = """
        SELECT c.*, e.title AS episode_title, e.file_path AS episode_file, s.title AS show_title
        FROM clips c LEFT JOIN episodes e ON e.id = c.episode_id LEFT JOIN shows s ON s.id = e.show_id"""

    def list_clips(self, episode_id: int | None = None) -> list[dict]:
        if episode_id is None:
            return self._all(self._CLIP_SELECT + " ORDER BY c.created_at DESC, c.id DESC")
        return self._all(self._CLIP_SELECT + " WHERE c.episode_id = ? ORDER BY c.start", (episode_id,))

    def delete_clip(self, clip_id: int):
        self._write("DELETE FROM clips WHERE id = ?", (clip_id,))

    # ------------------------------------------------------------------ download queue
    def queue_downloads(self, episode_ids: list[int], priority: bool = False):
        """Remember downloads so they resume after a restart (already-queued ones keep their place,
        but priority=True moves them to the front)."""
        with self._lock, self.conn:
            seq = self.conn.execute("SELECT COALESCE(MAX(seq), 0) FROM download_queue").fetchone()[0]
            for eid in episode_ids:
                seq += 1
                self.conn.execute(
                    """INSERT INTO download_queue (episode_id, seq, priority) VALUES (?, ?, ?)
                       ON CONFLICT(episode_id) DO UPDATE SET priority = MAX(priority, excluded.priority)""",
                    (eid, seq, int(priority)))

    def unqueue_downloads(self, episode_ids: list[int]):
        with self._lock, self.conn:
            self.conn.executemany("DELETE FROM download_queue WHERE episode_id = ?", [(i,) for i in episode_ids])

    def queued_downloads(self) -> list[int]:
        """Episode ids waiting to download, in the order to download them."""
        return [r["episode_id"] for r in self._all(
            "SELECT episode_id FROM download_queue ORDER BY priority DESC, seq")]

    # ------------------------------------------------------------------ transcription queue
    def queue_transcriptions(self, episode_ids: list[int], front: bool = False):
        """Remember a Transcribe All batch so it resumes after a restart (already-queued ones keep their
        place; front=True puts these first)."""
        with self._lock, self.conn:
            if front:
                seq = self.conn.execute("SELECT COALESCE(MIN(seq), 0) FROM transcribe_queue").fetchone()[0]
                seq -= len(episode_ids) + 1
            else:
                seq = self.conn.execute("SELECT COALESCE(MAX(seq), 0) FROM transcribe_queue").fetchone()[0]
            for eid in episode_ids:
                seq += 1
                self.conn.execute(
                    "INSERT INTO transcribe_queue (episode_id, seq) VALUES (?, ?) ON CONFLICT(episode_id) DO "
                    + ("UPDATE SET seq = excluded.seq" if front else "NOTHING"), (eid, seq))

    def unqueue_transcriptions(self, episode_ids: list[int] | None = None):
        """Forget these queued transcriptions, or all of them."""
        with self._lock, self.conn:
            if episode_ids is None:
                self.conn.execute("DELETE FROM transcribe_queue")
            else:
                self.conn.executemany("DELETE FROM transcribe_queue WHERE episode_id = ?",
                                      [(i,) for i in episode_ids])

    def queued_transcriptions(self) -> list[int]:
        return [r["episode_id"] for r in self._all("SELECT episode_id FROM transcribe_queue ORDER BY seq")]

    def save_partial_transcript(self, episode_id: int, model: str, file_size: int, segments) -> None:
        """Remember how far speech-to-text got (segments: (start, end, text) in order)."""
        rows = [[float(s[0]), float(s[1]), str(s[2])] for s in segments]
        if not rows:
            return
        with self._lock, self.conn:
            self.conn.execute(
                """INSERT INTO partial_transcripts (episode_id, model, file_size, upto, segments, updated_at)
                   VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                   ON CONFLICT(episode_id) DO UPDATE SET model = excluded.model, file_size = excluded.file_size,
                       upto = excluded.upto, segments = excluded.segments, updated_at = excluded.updated_at""",
                (episode_id, model, int(file_size), rows[-1][1], json.dumps(rows)))

    def get_partial_transcript(self, episode_id: int) -> dict | None:
        row = self._one("SELECT * FROM partial_transcripts WHERE episode_id = ?", (episode_id,))
        if row:
            row["segments"] = [tuple(s) for s in json.loads(row["segments"])]
        return row

    def clear_partial_transcript(self, episode_id: int):
        self._write("DELETE FROM partial_transcripts WHERE episode_id = ?", (episode_id,))

    def stats(self) -> dict:
        return self._one("""SELECT (SELECT COUNT(*) FROM shows) AS shows,
                                   (SELECT COUNT(*) FROM episodes) AS episodes,
                                   (SELECT COUNT(*) FROM episodes WHERE file_path != '') AS downloaded,
                                   (SELECT COUNT(*) FROM clips) AS clips""")
