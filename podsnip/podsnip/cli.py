"""Command-line clipping, for scripts and quick one-offs.

    python3 -m podsnip.cli episode.mp3 --start 12:30 --end 13:05 --preset vertical \\
        --title "Why clips fail" --transcript episode.srt -o clip.mp4
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import media, transcript
from .clipper import FRAMINGS, PRESETS, ClipError, ClipJob, Exporter, available_presets, default_output_path
from .util import format_time, parse_time


def main(argv=None) -> int:
    keys = [p.key for p in available_presets()]
    ap = argparse.ArgumentParser(prog="podsnip-cli", description="Cut a shareable clip from any audio/video file.")
    ap.add_argument("source", help="audio or video file (anything ffmpeg can read)")
    ap.add_argument("--start", "-s", required=True, help="start time, e.g. 12:30, 1:02:03.5, 754s")
    ap.add_argument("--end", "-e", help="end time")
    ap.add_argument("--duration", "-d", help="clip length instead of --end, e.g. 45s")
    ap.add_argument("--preset", "-p", default="vertical", choices=keys)
    ap.add_argument("--framing", default="blur", choices=list(FRAMINGS))
    ap.add_argument("--title", "-t", default="", help="headline drawn on the clip (video presets)")
    ap.add_argument("--subtitle", default="", help="smaller line under the title on audio-only sources")
    ap.add_argument("--transcript", help="SRT/VTT/JSON transcript of the source, used for burned-in captions")
    ap.add_argument("--cover", help="image to use for audio-only sources (defaults to embedded cover art)")
    ap.add_argument("--no-normalize", action="store_true", help="don't level the loudness")
    ap.add_argument("--fade", type=float, default=0.25, help="fade in/out seconds (0 to disable)")
    ap.add_argument("--srt", action="store_true", help="also write the captions as an .srt next to the clip")
    ap.add_argument("--output", "-o", help="output file (default: next to the source)")
    args = ap.parse_args(argv)

    try:
        start = parse_time(args.start)
        if args.end:
            end = parse_time(args.end)
        elif args.duration:
            end = start + parse_time(args.duration)
        else:
            ap.error("give --end or --duration")
        info = media.probe(args.source)
        if info.duration and start >= info.duration:
            raise ValueError(f"--start is past the end of the file ({format_time(info.duration, 1)} long)")
    except ValueError as e:
        ap.error(str(e))
    except media.MediaError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    segments = []
    if args.transcript:
        try:
            segments = transcript.parse_transcript(Path(args.transcript).read_bytes(), Path(args.transcript).suffix)
        except (OSError, transcript.TranscriptError) as e:
            print(f"error: transcript: {e}", file=sys.stderr)
            return 1

    cover = args.cover or ""
    tmp_cover = None
    if not cover and not info.has_video and info.has_cover:
        data = media.extract_cover(args.source)
        if data:
            import tempfile
            tmp_cover = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
            tmp_cover.write(data)
            tmp_cover.close()
            cover = tmp_cover.name

    job = ClipJob(source=args.source, info=info, start=start, end=min(end, info.duration or end), preset=args.preset,
                  framing=args.framing, title=args.title, subtitle=args.subtitle, segments=segments,
                  captions=bool(segments), normalize=not args.no_normalize, fade=max(args.fade, 0),
                  cover_image=cover, save_srt=args.srt)
    job.output = args.output or str(default_output_path(job, Path(args.source).resolve().parent, "",
                                                         Path(args.source).stem))
    print(f"Clipping {format_time(job.start, 2)} → {format_time(job.end, 2)} "
          f"({format_time(job.duration, 1)}) as {PRESETS[job.preset].label}")

    def progress(f):
        print(f"\r  {int(f * 100):3d}%", end="", flush=True)

    try:
        out = Exporter(job).run(progress)
    except ClipError as e:
        print(f"\nerror: {e}", file=sys.stderr)
        return 1
    finally:
        if tmp_cover:
            Path(tmp_cover.name).unlink(missing_ok=True)
    print(f"\nSaved {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
