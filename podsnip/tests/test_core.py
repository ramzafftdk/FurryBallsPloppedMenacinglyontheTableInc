"""Tests for everything except the GTK UI. Run with:  python3 -m unittest discover -s tests"""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("PODSNIP_HOME", tempfile.mkdtemp(prefix="podsnip-test-home-"))

from podsnip import archives, clipper, feeds, media, missing, transcript  # noqa: E402
from podsnip.db import Library, fts_query  # noqa: E402
from podsnip.transcript import Segment  # noqa: E402
from podsnip.util import format_time, parse_time, safe_filename  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fake_archive  # noqa: E402
from fake_archive import FakeArchive  # noqa: E402

HAVE_FFMPEG = shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None

FEED = b"""<?xml version="1.0"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd"
     xmlns:podcast="https://podcastindex.org/namespace/1.0">
<channel>
  <title>Example Cast</title>
  <itunes:author>Some Host</itunes:author>
  <description>&lt;p&gt;Talk &amp;amp; more&lt;/p&gt;</description>
  <itunes:image href="https://example.com/art.jpg"/>
  <item>
    <title>Ep 2</title><guid>g2</guid>
    <pubDate>Tue, 01 Dec 2026 08:30:00 +0000</pubDate>
    <itunes:duration>1:02:03</itunes:duration>
    <enclosure url="https://example.com/ep2.mp3" type="audio/mpeg" length="1"/>
    <podcast:transcript url="https://example.com/ep2.html" type="text/html"/>
    <podcast:transcript url="https://example.com/ep2.vtt" type="text/vtt"/>
  </item>
  <item>
    <title>Ep 1</title><guid>g1</guid>
    <itunes:duration>3600</itunes:duration>
    <enclosure url="https://example.com/ep1.mp4" type="video/mp4" length="1"/>
  </item>
</channel></rss>"""

SRT = """1
00:00:01,000 --> 00:00:04,000
Hello and welcome to the show.

2
00:00:04,500 --> 00:00:08,000
SAM: Today we talk about clipping podcasts.

3
00:00:08,200 --> 00:00:12,000
The best clips are short and have captions.
"""

VTT = """WEBVTT

00:01.000 --> 00:03.500
<v Alex>First line here</v>

00:03.600 --> 00:06.000 align:start
Second <b>line</b> here
"""


class TimeTests(unittest.TestCase):
    def test_parse(self):
        cases = {"90": 90, "1:30": 90, "1:02:03.5": 3723.5, "1h2m3s": 3723, "90s": 90, "1500ms": 1.5,
                 "2m": 120, "0:05,25": 5.25, " 12:00 ": 720}
        for text, want in cases.items():
            self.assertAlmostEqual(parse_time(text), want, msg=text)
        for bad in ("", "abc", "1:75", "1:2:3:4", "-5"):
            with self.assertRaises(ValueError, msg=bad):
                parse_time(bad)

    def test_format(self):
        self.assertEqual(format_time(0), "0:00.0")
        self.assertEqual(format_time(3723.456, 3), "1:02:03.456")
        self.assertEqual(format_time(59.99, 1), "1:00.0")
        self.assertEqual(format_time(None), "--:--")

    def test_safe_filename(self):
        self.assertEqual(safe_filename('a/b:c*?"<>|d'), "a b c d")
        self.assertEqual(safe_filename("..."), "untitled")


class FeedTests(unittest.TestCase):
    def test_parse_feed(self):
        show = feeds.parse_feed(FEED)
        self.assertEqual(show["title"], "Example Cast")
        self.assertEqual(show["author"], "Some Host")
        self.assertEqual(show["image_url"], "https://example.com/art.jpg")
        self.assertEqual(show["description"], "Talk & more")
        ep2, ep1 = show["episodes"]
        self.assertEqual(ep2["duration"], 3723)
        self.assertTrue(ep2["pub_date"].startswith("2026-12-01T08:30"))
        self.assertEqual(ep2["transcript_url"], "https://example.com/ep2.vtt")   # timed format preferred
        self.assertEqual(ep1["media_type"], "video/mp4")
        self.assertEqual(ep1["transcript_url"], "")

    def test_bad_feed(self):
        with self.assertRaises(feeds.FeedError):
            feeds.parse_feed(b"<html><body>nope</body></html>")
        with self.assertRaises(feeds.FeedError):
            feeds.parse_feed(b"not xml at all")

    def test_rejects_non_http(self):
        with self.assertRaises(feeds.FeedError):
            feeds.fetch_bytes("file:///etc/passwd")


class _MediaServer:
    """Local HTTP server for download tests. mode: "range" (supports resuming), "norange",
    "truncate" (stops half-way), "missing" (404)."""

    def __init__(self, data: bytes):
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        outer = self
        self.data, self.mode, self.ranges = data, "range", []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                if outer.mode == "missing":
                    self.send_error(404)
                    return
                rng = self.headers.get("Range")
                outer.ranges.append(rng)
                start = int(rng[6:-1]) if rng and outer.mode != "norange" else 0
                body = outer.data[start:]
                self.send_response(206 if start else 200)
                if start:
                    self.send_header("Content-Range", f"bytes {start}-{len(outer.data) - 1}/{len(outer.data)}")
                self.send_header("Content-Type", "audio/mpeg")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body[:len(body) // 2] if outer.mode == "truncate" else body)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}/ep.mp3"

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


class DownloadTests(unittest.TestCase):
    def setUp(self):
        self.data = os.urandom(900_000)
        self.server = _MediaServer(self.data)
        self.addCleanup(self.server.close)
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)

    def part(self, content: bytes):
        (self.dir / "Ep 1.mp3.part").write_bytes(content)

    def test_resumes_partial_file(self):
        self.part(self.data[:300_000])
        path = feeds.download_file(self.server.url, self.dir, "Ep 1")
        self.assertEqual(path.read_bytes(), self.data)
        self.assertEqual(self.server.ranges, ["bytes=300000-"])
        self.assertEqual(feeds.partial_downloads(self.dir, "Ep 1"), [])

    def test_restarts_when_server_cannot_resume(self):
        self.server.mode = "norange"
        self.part(b"x" * 300_000)
        path = feeds.download_file(self.server.url, self.dir, "Ep 1")
        self.assertEqual(path.read_bytes(), self.data)

    def test_dropped_connection_is_kept_and_resumed(self):
        self.server.mode = "truncate"
        with self.assertRaises(feeds.DownloadError) as cm:
            feeds.download_file(self.server.url, self.dir, "Ep 1")
        self.assertTrue(cm.exception.transient)
        [part] = feeds.partial_downloads(self.dir, "Ep 1")
        self.assertEqual(part.stat().st_size, 450_000)
        self.server.mode = "range"
        self.assertEqual(feeds.download_file(self.server.url, self.dir, "Ep 1").read_bytes(), self.data)

    def test_missing_file_is_permanent(self):
        self.server.mode = "missing"
        with self.assertRaises(feeds.DownloadError) as cm:
            feeds.download_file(self.server.url, self.dir, "Ep 1")
        self.assertFalse(cm.exception.transient)

    def test_cancel_keeps_partial_until_discarded(self):
        import threading
        cancel = threading.Event()

        def progress(_frac, done):
            if done >= 256 * 1024:
                cancel.set()

        with self.assertRaises(feeds.Cancelled):
            feeds.download_file(self.server.url, self.dir, "Ep 1", progress, cancel)
        self.assertEqual(len(feeds.partial_downloads(self.dir, "Ep 1")), 1)
        feeds.discard_partial(self.dir, "Ep 1")
        self.assertEqual(feeds.partial_downloads(self.dir, "Ep 1"), [])

    def test_size_estimates(self):
        ref = [{"media_size": 60_000_000, "duration": 3750, "file_path": ""},   # 16 kB/s
               {"media_size": 1, "duration": 3000, "file_path": ""}]            # junk length: ignored
        todo = [{"media_size": 50_000_000, "duration": 3000},                   # listed: used as is
                {"media_size": 0, "duration": 1000},                            # 1000 s × 16 kB/s
                {"media_size": 0, "duration": 0}]                               # no clue: typical size
        total, estimated = feeds.estimate_download_size(todo, ref)
        self.assertEqual(estimated, 2)
        self.assertEqual(total, 50_000_000 + 16_000_000 + 60_000_000)
        total, estimated = feeds.estimate_download_size([{"duration": 1800, "media_type": "audio/mpeg"}], [])
        self.assertEqual((total, estimated), (1800 * feeds.TYPICAL_AUDIO_BYTES_PER_SEC, 1))


class TranscriptTests(unittest.TestCase):
    def test_srt(self):
        segs = transcript.parse_transcript(SRT, "srt")
        self.assertEqual(len(segs), 3)
        self.assertEqual(segs[1].speaker, "SAM")
        self.assertEqual(segs[1].text, "Today we talk about clipping podcasts.")
        self.assertEqual((segs[2].start, segs[2].end), (8.2, 12.0))

    def test_vtt(self):
        segs = transcript.parse_transcript(VTT)
        self.assertEqual([s.text for s in segs], ["First line here", "Second line here"])
        self.assertEqual(segs[0].speaker, "Alex")
        self.assertEqual(segs[1].start, 3.6)

    def test_word_level_json_is_merged(self):
        words = "This is a word level transcript. And a second sentence follows here.".split()
        data = {"segments": [{"startTime": i * 0.4, "endTime": i * 0.4 + 0.35, "body": w, "speaker": "A"}
                             for i, w in enumerate(words)]}
        segs = transcript.parse_transcript(json.dumps(data), "application/json")
        self.assertLess(len(segs), len(words))
        self.assertEqual(" ".join(s.text for s in segs), " ".join(words))

    def test_find_quote(self):
        segs = transcript.parse_transcript(SRT)
        self.assertEqual(transcript.find_quote(segs, "clipping podcasts"), [(1, 1)])
        self.assertEqual(transcript.find_quote(segs, "podcasts. The best"), [(1, 2)])   # crosses lines
        self.assertEqual(transcript.find_quote(segs, "capt"), [(2, 2)])                 # prefix match
        self.assertEqual(transcript.find_quote(segs, "nothing like this"), [])

    def test_caption_chunks_are_relative_and_short(self):
        segs = transcript.parse_transcript(SRT)
        chunks = transcript.caption_chunks(segs, 4.0, 12.0, max_chars=24)
        self.assertTrue(chunks)
        self.assertGreaterEqual(chunks[0][0], 0)
        self.assertLessEqual(chunks[-1][1], 8.0 + 1e-6)
        for a, b, text in chunks:
            self.assertLess(a, b)
            self.assertLessEqual(len(text), 40)
        ass = transcript.build_ass(chunks, 1080, 1920)
        self.assertIn("PlayResY: 1920", ass)
        self.assertIn("Dialogue:", ass)
        self.assertIn("-->", transcript.build_srt(chunks))

    def test_garbage_rejected(self):
        with self.assertRaises(transcript.TranscriptError):
            transcript.parse_transcript("just some words")


class _FakeWhisper:
    """Stands in for a faster-whisper model: one 4-second line every 5 seconds of audio it's given."""

    def __init__(self):
        self.lengths = []

    def transcribe(self, audio, vad_filter=True):
        from types import SimpleNamespace
        seconds = len(audio) / 16000
        self.lengths.append(seconds)
        segs = (SimpleNamespace(start=float(t), end=float(t) + 4, text=f"line at {t}")
                for t in range(0, int(seconds), 5))
        return segs, SimpleNamespace(duration=seconds)


class ArchiveSearchTests(unittest.TestCase):
    def setUp(self):
        self.fake = FakeArchive()
        self.addCleanup(self.fake.close)
        for name, value in (("ARCHIVE", self.fake.url), ("WAYBACK", self.fake.url), ("RETRY_WAITS", (0.01,))):
            self.addCleanup(setattr, archives, name, getattr(archives, name))
            setattr(archives, name, value)
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        self.lib = Library(Path(tmp) / "lib.db")
        self.addCleanup(self.lib.close)
        self.sid = self.lib.add_show("Test Cast", self.fake.feed_url)
        self.lib.sync_feed(self.sid, feeds.parse_feed(self.fake.rss(fake_archive.MISSING))["episodes"])
        self.sync = lambda: self.lib.sync_feed_counts(self.sid, feeds.fetch_feed(self.fake.feed_url)["episodes"])
        self.assertEqual(self.sync(), (0, 1))                       # 28 was deleted from the feed

    def search(self):
        return archives.search(self.lib.get_show(self.sid), self.lib.list_episodes(self.sid))

    def test_finds_each_kind(self):
        r = self.search()
        got = {f.title: f.source for f in r.found}
        self.assertEqual(got, {"Ep. 5 - Story 5": archives.OLD_LINK, "Ep. 9 - Story 9": archives.WAYBACK_MACHINE,
                               "Test Cast Ep 14: Story 14": archives.INTERNET_ARCHIVE,
                               "Ep. 28 - Story 28": archives.INTERNET_ARCHIVE,
                               "Bonus: Live in Oslo": archives.INTERNET_ARCHIVE})
        self.assertEqual([g["number"] for g in r.skipped], [20])
        self.assertEqual([u["title"] for u in r.unfound], ["Ep. 25"])  # not the look-alike or the dark item
        self.assertEqual(r.problems, [])
        self.assertTrue(all(f.sure and f.media_size == len(self.fake.audio) for f in r.found))

        # Add them: the gaps close, and nothing that was found counts as missing any more.
        ids = self.lib.add_found_episodes(self.sid, r.found)
        self.lib.set_gap_notes(self.sid, [(g["id"], "skipped", "") for g in r.skipped])
        eps = self.lib.list_episodes(self.sid)
        gaps = missing.apply_notes(missing.find_gaps(eps), self.lib.gap_notes(self.sid))
        self.assertEqual([(g["number"], g["note"]) for g in gaps], [(25, ""), (20, "skipped")])
        self.assertEqual(missing.count_missing(missing.missing_list(eps, gaps)), 1)
        self.assertEqual(self.lib.add_found_episodes(self.sid, r.found), ids)       # adding twice is harmless
        self.assertEqual(len(self.lib.list_episodes(self.sid)), len(eps))

        # Each one really downloads, and a refresh of the feed leaves them alone.
        for eid in ids:
            path = feeds.download_file(self.lib.get_episode(eid)["media_url"], Path(tempfile.mkdtemp(dir=Path(
                self.lib.path).parent)), "x")
            self.assertEqual(path.read_bytes(), self.fake.audio)
        self.assertEqual(self.sync(), (0, 0))
        self.assertTrue(all(self.lib.get_episode(i)["archive_source"] for i in ids))

    def test_back_in_the_feed(self):
        ids = self.lib.add_found_episodes(self.sid, self.search().found)
        self.lib.sync_feed(self.sid, feeds.parse_feed(self.fake.rss((14, 20, 25)))["episodes"])   # 5, 9, 28 return
        back = [e for e in map(self.lib.get_episode, ids) if not e["archive_source"]]
        self.assertEqual(sorted(e["title"] for e in back), ["Ep. 28 - Story 28", "Ep. 5 - Story 5", "Ep. 9 - Story 9"])
        self.assertTrue(all(e["media_url"].startswith(self.fake.url + "/pub/") and not e["removed_at"] for e in back))

    def test_an_archive_that_is_down(self):
        self.fake.down = {"ia"}
        r = self.search()
        self.assertEqual(r.problems, [archives.INTERNET_ARCHIVE])
        self.assertEqual({f.title for f in r.found}, {"Ep. 5 - Story 5", "Ep. 9 - Story 9"})      # the rest still works
        self.fake.down = {"wayback"}
        r = self.search()
        self.assertEqual(r.problems, [archives.WAYBACK_MACHINE])
        self.assertEqual({f.title for f in r.found}, {"Test Cast Ep 14: Story 14", "Ep. 28 - Story 28"})
        self.assertEqual(r.skipped, [])

    def test_lost_file_still_in_the_feed(self):
        ep = next(e for e in self.lib.list_episodes(self.sid) if e["title"] == "Ep. 3 - Story 3")
        self.lib.update_episode(ep["id"], file_path="/nonexistent/3.mp3")
        f = next(f for f in self.search().found if f.episode_id == ep["id"])
        self.assertEqual(f.source, archives.FEED_LINK)
        self.lib.add_found_episodes(self.sid, [f])
        self.assertEqual(self.lib.get_episode(ep["id"])["archive_source"], "")       # it never left the feed

    def test_cancel(self):
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(feeds.Cancelled):
            archives.search(self.lib.get_show(self.sid), self.lib.list_episodes(self.sid), cancel=cancel)

    def test_core_url(self):
        self.assertEqual(archives.core_url("https://www.podtrac.com/pts/redirect.mp3/pdst.fm/e/mgln.ai/e/121/"
                                           "traffic.megaphone.fm/ABC123.mp3?updated=17"), "traffic.megaphone.fm/ABC123.mp3")
        self.assertEqual(archives.core_url("https://media.example.com/a/b.mp3"), "media.example.com/a/b.mp3")

    def test_series_with_and_without_the_show_name(self):
        eps = _numbered(1, [n for n in range(1, 21) if n != 9], "Guest | Test Cast Sunday Special Ep. {n}",
                        extra={"show_title": "Test Cast"})
        self.assertEqual([g["number"] for g in missing.find_gaps(eps)], [9])
        eps += _numbered(1, [9], "Sunday Special Ep {n}: Guest", start_id=100, extra={"show_title": "Test Cast"})
        self.assertEqual(missing.find_gaps(eps), [])


@unittest.skipUnless(importlib.util.find_spec("numpy"), "needs numpy (Podsnip's own Python has it)")
class ResumeTranscriptionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        self.audio = os.path.join(tmp, "a.wav")
        subprocess.run([media.FFMPEG, "-v", "error", "-f", "lavfi", "-i", "sine=f=300:d=60", self.audio], check=True)
        if "faster_whisper" not in sys.modules:          # the real one isn't needed: the model is faked
            sys.modules["faster_whisper"] = types.SimpleNamespace(WhisperModel=None)
            self.addCleanup(sys.modules.pop, "faster_whisper")
        self.model = _FakeWhisper()
        transcript._KEPT_MODELS["fake-test"] = self.model
        self.addCleanup(transcript._KEPT_MODELS.pop, "fake-test")

    def run_engine(self, resume=None, stop_after=None):
        cancel = threading.Event()
        saved = []

        def checkpoint(segs, final):
            if final:
                saved[:] = list(segs)
            elif stop_after and len(segs) >= stop_after:
                cancel.set()                            # like closing Podsnip part-way
        try:
            out = transcript._transcribe_faster_whisper(self.audio, "fake-test", 60, None, cancel, None, True,
                                                        resume, checkpoint)
        except transcript.TranscriptError:
            return None, saved
        return out, saved

    def test_continues_where_it_stopped(self):
        full, _ = self.run_engine()
        self.assertEqual([s.start for s in full], [float(t) for t in range(0, 60, 5)])
        out, saved = self.run_engine(stop_after=4)
        self.assertIsNone(out)
        self.assertEqual([s.end for s in saved], [4.0, 9.0, 14.0, 19.0])        # progress kept on cancel
        out, _ = self.run_engine(resume=saved)
        self.assertAlmostEqual(self.model.lengths[-1], 41, delta=0.1)        # only the rest was decoded
        self.assertEqual(out[:4], saved)
        self.assertEqual(out[4].start, 19.0)                                # times are for the whole file
        self.assertTrue(all(a.start < b.start for a, b in zip(out, out[1:])))
        self.assertEqual(out[-1].text, "line at 40")

    def test_progress_saver(self):
        calls = []
        saver = transcript.ProgressSaver(lambda segs: calls.append(len(segs)))
        segs = [transcript.Segment(0, 1, "a")]
        saver(segs)                                     # too soon to save
        saver.save()                                    # e.g. the window closing
        saver.save()                                    # nothing new: not saved twice
        segs.append(transcript.Segment(1, 2, "b"))
        saver(segs, final=True)
        self.assertEqual(calls, [1, 2])


def _numbered(show_id, numbers, fmt="Ep. {n} - Story", start_id=1, extra=None):
    """Episode records like the library returns, numbered as given, one day apart, newest first."""
    eps = [{"id": start_id + i, "show_id": show_id, "show_title": "S", "title": fmt.format(n=n),
            "pub_date": f"2026-{1 + n // 28:02d}-{1 + n % 28:02d}T08:00:00", "file_path": "",
            "removed_at": "", **(extra or {})} for i, n in enumerate(numbers)]
    return sorted(eps, key=lambda e: e["pub_date"], reverse=True)


class MissingTests(unittest.TestCase):
    def test_title_numbers(self):
        self.assertEqual(missing.title_number("Ep. 209 - Protesters"), ("", "Ep. ", 209))
        self.assertEqual(missing.title_number("#12: Pilot"), ("", "#", 12))
        self.assertEqual(missing.title_number("Episode 7 | Guest"), ("", "Episode ", 7))
        self.assertEqual(missing.title_number("Guest Name | The Show Sunday Special Ep. 64"),
                         ("the show sunday special", "The Show Sunday Special Ep. ", 64))
        self.assertIsNone(missing.title_number("Bonus: behind the scenes"))
        self.assertIsNone(missing.title_number("Top 10 moments"))

    def test_gaps_per_series(self):
        main = [n for n in range(1, 41) if n not in (7, 12, 13)]
        special = [n for n in range(1, 16) if n != 4]
        eps = sorted(_numbered(1, main) + _numbered(1, special, "Guest | Sunday Special Ep. {n}", start_id=100),
                     key=lambda e: e["pub_date"], reverse=True)
        gaps = missing.find_gaps(eps)
        self.assertEqual(sorted((g["series"], g["number"]) for g in gaps),
                         [("", 7), ("", 12), ("", 13), ("sunday special", 4)])
        g12 = next(g for g in gaps if g["number"] == 12 and not g["series"])
        self.assertEqual((g12["title"], g12["older_number"], g12["newer_number"]), ("Ep. 12", 11, 14))
        self.assertLess(g12["id"], 0)
        self.assertEqual(g12["id"], missing.find_gaps(eps)[[g["id"] for g in gaps].index(g12["id"])]["id"])
        listed = [e["title"].split(" - ")[0] for e in missing.interleave([e for e in eps if e["id"] < 100], gaps)]
        self.assertEqual(listed[listed.index("Ep. 14"):listed.index("Ep. 11") + 1],
                         ["Ep. 14", "Ep. 13", "Ep. 12", "Ep. 11"])               # in place, newest first

    def test_no_gaps_when_numbering_is_not_a_sequence(self):
        self.assertEqual(missing.find_gaps(_numbered(1, [1, 2, 4, 5, 6, 8])), [])           # too few
        self.assertEqual(missing.find_gaps(_numbered(1, range(1, 60, 2))), [])             # half missing
        self.assertEqual(missing.find_gaps(_numbered(1, range(1, 30))), [])                # nothing missing

    def test_feed_numbers_win_over_titles(self):
        eps = _numbered(1, [n for n in range(1, 21) if n != 9], "Untitled chat {n}")
        for ep in eps:
            ep["episode_number"] = int(ep["title"].split()[-1])
            ep["title"] = "A chat"
        self.assertEqual([(g["title"], g["number"]) for g in missing.find_gaps(eps)], [("Episode 9", 9)])

    def test_feed_episode_numbers_are_parsed(self):
        data = b"""<?xml version="1.0"?><rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">
<channel><title>N</title><item><title>A</title><guid>a</guid><itunes:episode>42</itunes:episode>
<itunes:season>3</itunes:season></item><item><title>B</title><guid>b</guid></item></channel></rss>"""
        a, b = feeds.parse_feed(data)["episodes"]
        self.assertEqual((a["number"], a["season"], b["number"], b["season"]), (42, 3, 0, 0))


class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.lib = Library(":memory:")
        self.addCleanup(self.lib.close)

    def test_feed_sync_and_local(self):
        show = feeds.parse_feed(FEED)
        sid = self.lib.add_show(show["title"], "https://example.com/feed", author=show["author"])
        self.assertEqual(self.lib.sync_feed(sid, show["episodes"]), 2)
        self.assertEqual(self.lib.sync_feed(sid, show["episodes"]), 0)          # idempotent
        eps = self.lib.list_episodes(sid)
        self.assertEqual([e["title"] for e in eps], ["Ep 2", "Ep 1"])
        ep_id = eps[0]["id"]
        self.lib.update_episode(ep_id, file_path="/tmp/ep2.mp3", notes="good bit at 12m")
        show["episodes"][0]["title"] = "Ep 2 (renamed)"
        self.lib.sync_feed(sid, show["episodes"])
        ep = self.lib.get_episode(ep_id)
        self.assertEqual(ep["title"], "Ep 2 (renamed)")
        self.assertEqual(ep["file_path"], "/tmp/ep2.mp3")                       # local fields kept
        self.assertEqual(ep["notes"], "good bit at 12m")
        local = self.lib.get_or_create_local_show("My Files")
        self.assertEqual(local, self.lib.get_or_create_local_show("my files"))
        e1 = self.lib.add_local_episode(local, "clip source", "/x/a.mp4", 30, True)
        self.assertEqual(e1, self.lib.add_local_episode(local, "dupe", "/x/a.mp4"))
        self.assertEqual(len(self.lib.list_episodes(text="renamed")), 1)

    def test_downloaded_filter_and_order(self):
        show = feeds.parse_feed(FEED)
        sid = self.lib.add_show(show["title"], "https://example.com/feed")
        self.lib.sync_feed(sid, show["episodes"])
        ep2, ep1 = (e["id"] for e in self.lib.list_episodes(sid))
        self.assertEqual(self.lib.list_episodes(downloaded=True), [])
        self.lib.update_episode(ep1, file_path="/tmp/ep1.mp3", downloaded_at="2026-12-09T10:00:00")
        self.lib.update_episode(ep2, file_path="/tmp/ep2.mp3", downloaded_at="2026-12-09T09:00:00")
        by_pub = [e["id"] for e in self.lib.list_episodes(downloaded=True)]
        by_download = [e["id"] for e in self.lib.list_episodes(downloaded=True, recent_downloads_first=True)]
        self.assertEqual(by_pub, [ep2, ep1])
        self.assertEqual(by_download, [ep1, ep2])                               # newest download first
        self.lib.update_episode(ep2, file_path="")
        self.assertEqual([e["id"] for e in self.lib.list_episodes(downloaded=False)], [ep2])
        self.assertEqual(self.lib.stats()["downloaded"], 1)

    def test_old_database_is_upgraded(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        path = os.path.join(tmp, "old.db")
        lib = Library(path)
        sid = lib.add_show("S")
        lib.add_local_episode(sid, "E", "/x/e.mp3")
        lib.conn.execute("ALTER TABLE episodes DROP COLUMN downloaded_at")      # as written by 0.1.0
        lib.close()
        lib = Library(path)
        self.addCleanup(lib.close)
        self.assertEqual(lib.list_episodes(downloaded=True, recent_downloads_first=True)[0]["title"], "E")

    def test_episodes_deleted_from_the_feed(self):
        sid = self.lib.add_show("S", "https://example.com/s")
        feed = [{"guid": f"g{i}", "title": f"Ep. {i}", "media_url": f"u{i}",
                 "pub_date": f"2026-01-{i + 1:02d}T08:00:00"} for i in range(1, 21)]
        self.assertEqual(self.lib.sync_feed_counts(sid, feed), (20, 0))
        removed = {e["title"]: e for e in self.lib.list_episodes(sid)}
        self.assertEqual(self.lib.sync_feed_counts(sid, [e for e in feed if e["guid"] != "g7"]), (0, 1))
        self.assertTrue(self.lib.get_episode(removed["Ep. 7"]["id"])["removed_at"])
        self.assertEqual(self.lib.sync_feed_counts(sid, [e for e in feed if e["guid"] != "g7"]), (0, 0))
        # A feed that only lists its latest episodes: older ones aged out, they weren't deleted.
        self.assertEqual(self.lib.sync_feed_counts(sid, feed[-5:]), (0, 0))
        self.assertFalse(self.lib.get_episode(removed["Ep. 2"]["id"])["removed_at"])
        # Back in the feed: no longer marked.
        self.lib.sync_feed_counts(sid, feed)
        self.assertEqual(self.lib.get_episode(removed["Ep. 7"]["id"])["removed_at"], "")
        # Every id changed at once (the feed moved host): not 20 deletions.
        moved = [dict(e, guid="new-" + e["guid"]) for e in feed]
        self.assertEqual(self.lib.sync_feed_counts(sid, moved), (20, 0))
        # Imported files and an empty feed never count as deleted.
        self.lib.add_local_episode(sid, "My own file", "/x/own.mp3", pub_date="2026-01-15T00:00:00")
        self.assertEqual(self.lib.sync_feed_counts(sid, []), (0, 0))
        self.assertEqual([e for e in self.lib.list_episodes(sid) if e["removed_at"]], [])

    def test_transcription_queue_and_progress_survive_restarts(self):
        sid = self.lib.add_show("S", "https://example.com/s")
        ids = [self.lib.upsert_feed_episode(sid, {"guid": f"g{i}", "title": f"E{i}", "media_url": f"u{i}"})[0]
               for i in range(4)]
        self.lib.queue_transcriptions(ids[:3])
        self.lib.queue_transcriptions([ids[0], ids[3]])                         # already queued keeps its place
        self.assertEqual(self.lib.queued_transcriptions(), ids)
        self.lib.queue_transcriptions([ids[2]], front=True)                     # e.g. the editor's, first
        self.assertEqual(self.lib.queued_transcriptions(), [ids[2], ids[0], ids[1], ids[3]])
        self.lib.unqueue_transcriptions([ids[0]])
        self.lib.delete_episode(ids[1])
        self.assertEqual(self.lib.queued_transcriptions(), [ids[2], ids[3]])
        self.lib.unqueue_transcriptions()
        self.assertEqual(self.lib.queued_transcriptions(), [])

        self.lib.save_partial_transcript(ids[2], "base", 1234, [(0, 4, "one"), (5, 9.5, "two")])
        part = self.lib.get_partial_transcript(ids[2])
        self.assertEqual((part["model"], part["file_size"], part["upto"]), ("base", 1234, 9.5))
        self.assertEqual(part["segments"], [(0, 4, "one"), (5, 9.5, "two")])
        self.lib.set_segments(ids[2], [Segment(0, 4, "one")])                   # finished: progress dropped
        self.assertIsNone(self.lib.get_partial_transcript(ids[2]))

    def test_download_queue_survives_restarts(self):
        sid = self.lib.add_show("S", "https://example.com/s")
        ids = [self.lib.upsert_feed_episode(sid, {"guid": f"g{i}", "title": f"E{i}", "media_url": f"u{i}",
                                                  "media_size": 1000 * i})[0] for i in range(4)]
        self.assertEqual(self.lib.get_episode(ids[3])["media_size"], 3000)
        self.lib.queue_downloads(ids[:3])
        self.lib.queue_downloads([ids[2], ids[3]], priority=True)               # asked for directly
        self.assertEqual(self.lib.queued_downloads(), [ids[2], ids[3], ids[0], ids[1]])
        self.lib.unqueue_downloads([ids[2]])
        self.lib.delete_episode(ids[3])                                         # removed from library
        self.assertEqual(self.lib.queued_downloads(), [ids[0], ids[1]])

    def test_quote_search_pages_through_everything(self):
        feed_show = self.lib.add_show("Feed", "https://example.com/f")
        local_show = self.lib.add_show("Local")
        on_disk = self.lib.add_local_episode(local_show, "On disk", "/x/a.mp3")
        remote, _ = self.lib.upsert_feed_episode(feed_show, {"guid": "r", "title": "Remote", "media_url": "u"})
        for eid, n in ((on_disk, 130), (remote, 45)):
            self.lib.set_segments(eid, [Segment(i, i + 1, f"line {i} about the salary cap") for i in range(n)])
        self.assertEqual(self.lib.count_segments("salary cap"), 175)
        pages, offset = [], 0
        while page := self.lib.search_segments("salary cap", limit=50, offset=offset):
            pages.append(page)
            offset += len(page)
        ids = [r["id"] for page in pages for r in page]
        self.assertEqual([len(p) for p in pages], [50, 50, 50, 25])
        self.assertEqual(len(set(ids)), 175)                                      # no repeats, none missing
        self.assertEqual(ids, [r["id"] for r in self.lib.search_segments("salary cap", limit=None)])
        self.assertEqual(self.lib.count_segments("salary cap", show_id=feed_show), 45)
        self.assertEqual(self.lib.count_segments("salary cap", downloaded=True), 130)
        self.assertEqual(len(self.lib.search_segments("salary", limit=None, show_id=local_show)), 130)
        self.assertEqual(self.lib.count_segments("   "), 0)

    def test_transcript_search_and_cascade(self):
        sid = self.lib.add_show("S")
        eid = self.lib.add_local_episode(sid, "E", "/x/e.mp3", 100)
        self.lib.set_segments(eid, transcript.parse_transcript(SRT))
        hits = self.lib.search_segments("clips captions")
        self.assertEqual(len(hits), 1)
        self.assertIn("\x02", hits[0]["snippet"])
        self.assertEqual(self.lib.search_segments('"; DROP TABLE x; --'), [])  # quoted safely
        self.assertEqual(fts_query("  "), None)
        self.lib.add_clip(eid, "c", 1, 2, "vertical", {"a": 1})
        self.lib.delete_show(sid)
        self.assertEqual(self.lib.search_segments("clips"), [])                 # FTS rows cascade
        clips = self.lib.list_clips()
        self.assertEqual(len(clips), 1)
        self.assertIsNone(clips[0]["episode_id"])                               # clip records survive


@unittest.skipUnless(HAVE_FFMPEG, "ffmpeg not installed")
class MediaAndExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="podsnip-test-"))
        run = lambda *a: subprocess.run(["ffmpeg", "-v", "error", "-y", *a], check=True)  # noqa: E731
        enc = "libx264" if "libx264" in media.capabilities()["encoders"] else "mpeg4"
        run("-f", "lavfi", "-i", "testsrc2=s=640x360:r=25:d=6", "-f", "lavfi", "-i", "sine=f=440:d=6",
            "-c:v", enc, "-c:a", "aac", "-shortest", str(cls.tmp / "v.mp4"))
        run("-f", "lavfi", "-i", "sine=f=300:d=8", "-c:a", "aac", str(cls.tmp / "a.m4a"))
        cls.segs = transcript.parse_transcript(SRT)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_probe_and_waveform(self):
        info = media.probe(str(self.tmp / "v.mp4"))
        self.assertTrue(info.has_video and info.has_audio)
        self.assertEqual((info.width, info.height), (640, 360))
        self.assertAlmostEqual(info.duration, 6, delta=0.2)
        peaks = media.compute_waveform(str(self.tmp / "a.m4a"))
        self.assertAlmostEqual(len(peaks), 8 * media.WAVEFORM_RATE, delta=10)
        self.assertGreater(max(peaks), 0)
        with self.assertRaises(media.MediaError):
            media.probe(str(Path(__file__)))

    def _export(self, src, preset, start=1.0, end=4.0, **kw):
        info = media.probe(str(self.tmp / src))
        job = clipper.ClipJob(source=str(self.tmp / src), info=info, start=start, end=end, preset=preset,
                              title="A test clip title", segments=self.segs, **kw)
        job.output = str(clipper.default_output_path(job, self.tmp / "out", "Show", "Episode"))
        out = clipper.Exporter(job).run()
        return media.probe(out)

    def test_presets(self):
        expected = {"vertical": (1080, 1920), "square": (1080, 1080), "landscape": (1920, 1080),
                    "source": (640, 360)}
        for preset in clipper.available_presets():
            for src in ("v.mp4", "a.m4a"):
                with self.subTest(preset=preset.key, src=src):
                    out = self._export(src, preset.key)
                    if preset.kind == "copy":
                        self.assertGreater(out.duration, 2.0)
                        continue
                    self.assertAlmostEqual(out.duration, 3.0, delta=0.15)
                    self.assertTrue(out.has_audio)
                    if preset.kind == "audio":
                        self.assertFalse(out.has_video)
                    elif src == "v.mp4" or preset.key != "source":
                        self.assertEqual((out.width, out.height), expected[preset.key])
                    else:
                        self.assertEqual((out.width, out.height), (1920, 1080))  # audiogram default

    def test_framings(self):
        for framing in clipper.FRAMINGS:
            with self.subTest(framing=framing):
                out = self._export("v.mp4", "vertical", framing=framing)
                self.assertEqual((out.width, out.height), (1080, 1920))

    def test_bad_ranges(self):
        info = media.probe(str(self.tmp / "v.mp4"))
        for start, end in ((3, 3), (10, 12)):
            job = clipper.ClipJob(source=str(self.tmp / "v.mp4"), info=info, start=start, end=end,
                                  output=str(self.tmp / "x.mp4"))
            with self.assertRaises(clipper.ClipError):
                clipper.Exporter(job).run()

    def test_default_names(self):
        info = media.probe(str(self.tmp / "a.m4a"))
        job = clipper.ClipJob(source="a.m4a", info=info, start=754, end=760, preset="audio_m4a")
        self.assertEqual(clipper.default_output_path(job, self.tmp, "Show", "Ep 9").name, "Show - Ep 9 (12m34s).m4a")


if __name__ == "__main__":
    unittest.main()
