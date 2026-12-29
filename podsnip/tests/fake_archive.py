"""A pretend podcast host, Internet Archive and Wayback Machine on localhost, for testing archive searches.

"Test Cast" published weekly episodes 1-30 and a bonus. The library lacks:
  5  deleted from the feed, but the publisher still serves the file (an old feed copy has the link)
  9  deleted and gone from the publisher; the Wayback Machine saved the audio
  14 only the Internet Archive has it
  20 never existed: a fresh copy of the feed goes from 19 to 21
  25 nowhere (there is a look-alike from another show, and an item that can't be downloaded)
  "Bonus: Live in Oslo": deleted, no number gives it away, on the Internet Archive
and episode 28 is in the library but was deleted from the feed; the Internet Archive has it.
"""

import json
import threading
import urllib.parse
from datetime import date, timedelta
from email.utils import format_datetime
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

AUDIO = b"ID3" + bytes(range(256)) * 600
MISSING = (5, 9, 14, 20, 25)


def day(n: int) -> date:
    return date(2024, 1, 1) + timedelta(weeks=n - 1)


def title(n: int) -> str:
    return f"Ep. {n} - Story {n}"


class FakeArchive:
    def __init__(self, audio: bytes = AUDIO):
        self.audio = audio
        self.down: set[str] = set()         # "ia" or "wayback": answer like an outage
        self.requests: list[str] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_a):
                pass

            def do_GET(self):
                outer.handle(self)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.feed_url = self.url + "/feed.xml"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    # ---------------------------------------------------------------- what exists
    def media(self, n) -> str:
        return f"{self.url}/pub/{n}.mp3"

    def rss(self, skip=(), upto: int = 30, bonus: bool = False) -> bytes:
        def item(guid, name, d):
            when = format_datetime(datetime(d.year, d.month, d.day, 12, tzinfo=timezone.utc))
            return (f"<item><title>{name}</title><guid>{guid}</guid><pubDate>{when}</pubDate>"
                    f'<itunes:duration>{1800 + d.toordinal() % 97 * 7}</itunes:duration>'
                    f'<enclosure url="{self.media(guid)}" type="audio/mpeg" length="{len(self.audio)}"/></item>')
        items = [item(n, title(n), day(n)) for n in range(upto, 0, -1) if n not in skip]
        if bonus:
            items.append(item("bonus", "Bonus: Live in Oslo", day(12) + timedelta(days=3)))
        return ('<?xml version="1.0"?><rss xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd"><channel>'
                f"<title>Test Cast</title>{''.join(items)}</channel></rss>").encode()

    def items(self) -> list[dict]:
        return [
            {"identifier": "tc14", "title": "Test Cast Ep 14: Story 14", "creator": "Test Cast", "date": f"{day(14)}T00:00:00Z"},
            {"identifier": "tc28", "title": title(28), "creator": ["Test Cast"], "date": f"{day(28)}T00:00:00Z"},
            {"identifier": "bonus", "title": "Bonus - Live in Oslo", "creator": "Test Cast"},
            {"identifier": "other25", "title": "Ep. 25 - My Test Casting Couch", "creator": "Another Show", "date": f"{day(25)}"},
            {"identifier": "dark25", "title": "Ep. 25 - Gone", "creator": "Test Cast", "date": f"{day(25)}"},
        ]

    # ---------------------------------------------------------------- serving it
    def handle(self, h):
        self.requests.append(h.path)
        parts = urllib.parse.urlsplit(h.path)
        q = dict(urllib.parse.parse_qsl(parts.query))
        path = urllib.parse.unquote(parts.path)
        source = "ia" if path.startswith(("/services/", "/metadata/", "/download/")) else \
            "wayback" if path.startswith(("/cdx/", "/web/")) else ""
        if source in self.down:
            return self.reply(h, 200, b"<html>Temporarily Offline</html>", "text/html")
        copies = {f"{day(21) + timedelta(days=10):%Y%m%d}120000": self.rss((14, 20), 21, bonus=True),
                  f"{day(30) + timedelta(days=90):%Y%m%d}120000": self.rss((*MISSING, 28))}
        if path == "/feed.xml":
            return self.reply(h, 200, self.rss((*MISSING, 28)), "application/rss+xml")
        if path.startswith("/pub/"):
            name = path[5:-4]
            if name in ("9", "28", "bonus"):
                return self.reply(h, 404, b"", "text/plain")
            return self.reply(h, 200, self.audio, "audio/mpeg")
        if path == "/services/search/v1/scrape":
            return self.reply(h, 200, json.dumps({"items": self.items()}).encode(), "application/json")
        if path.startswith("/metadata/"):
            name = path.rsplit("/", 1)[1]
            meta = {"metadata": {"title": name}, "files": [
                {"name": f"{name}.ogg", "source": "derivative", "size": str(len(self.audio)), "length": "1800"},
                {"name": f"{name} v1.mp3", "source": "original", "size": str(len(self.audio)), "length": "30:00"},
                {"name": "cover.jpg", "source": "original", "size": "999999"}]}
            if name == "dark25":
                meta = {"is_dark": True}
            return self.reply(h, 200, json.dumps(meta).encode(), "application/json")
        if path.startswith("/download/"):
            return self.reply(h, 200, self.audio, "audio/mpeg")
        if path == "/cdx/search/cdx":
            if q.get("matchType") == "prefix":
                rows = [f"20240401000000 302 {self.media(9)}", f"20240301000000 200 {self.media(9)}"] \
                    if q["url"].endswith("/pub/9.mp3") else []
            else:
                rows = [f"{ts} 200 {self.feed_url}" for ts in copies] if q["url"] == self.feed_url else []
            return self.reply(h, 200, "\n".join(rows).encode(), "text/plain")
        if path.startswith("/web/"):
            ts, _, original = path[5:].partition("id_/")
            if original == self.feed_url and ts in copies:
                return self.reply(h, 200, copies[ts], "application/xml")
            if original == self.media(9) and ts == "20240301000000":
                return self.reply(h, 200, self.audio, "audio/mpeg")
        return self.reply(h, 404, b"", "text/plain")

    def reply(self, h, status, body: bytes, kind: str):
        rng = h.headers.get("Range", "")
        total = len(body)
        if status == 200 and rng.startswith("bytes=") and kind.startswith("audio"):
            a, _, b = rng[6:].partition("-")
            start, end = int(a), min(int(b) if b else total - 1, total - 1)
            body, status = body[start:end + 1], 206
        h.send_response(status)
        h.send_header("Content-Type", kind)
        h.send_header("Content-Length", str(len(body)))
        if status == 206:
            h.send_header("Content-Range", f"bytes {start}-{end}/{total}")
        h.end_headers()
        try:
            h.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass
