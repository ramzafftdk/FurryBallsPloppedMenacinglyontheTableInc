# Podsnip

A Linux desktop app (GTK 4 + libadwaita) for cataloging podcasts and cutting short, shareable clips out of any
audio or video file.

**Typical flow:** subscribe to a show (or drop in a file) → open an episode → find the moment (by ear, on the
waveform, or by searching the transcript for what was said) → mark IN/OUT → export a vertical, square or
landscape clip with a headline and burned-in captions.

## Features

**Catalog**
- Subscribe to podcasts by RSS feed. Episodes, artwork and descriptions are synced, and **Refresh** picks up new
  episodes. Download episodes with one click, or a whole show with **Download All**: it checks the feed, shows
  roughly how much disk space the episodes need (from the feed's file sizes, estimated from episode lengths where
  the feed doesn't say) next to your free space, then downloads two at a time, newest first. Each show's header
  and each episode row show sizes too. Downloads survive closing Podsnip: unfinished ones continue the next
  time you open it, partly downloaded files resume where they stopped, and a full disk pauses the queue instead
  of failing it. **Stop Downloads** (or the ✕ on a row) cancels. **Downloaded** in the sidebar lists everything on your computer,
  newest download first, and the **All / Downloaded** switch narrows any show to what's ready to clip.
- **Missing episodes.** Each podcast's **Missing** filter (with a count, e.g. "Missing (24)") lists what's gone:
  numbers skipped in the episode numbering (from the feed's episode numbers, or titles such as "Ep. 209 - …";
  each numbered series, e.g. a "Sunday Special Ep. N" run, is checked on its own) show as **Missing** placeholders
  in their place in the list; episodes the publisher has deleted from the feed are marked **Deleted** when a
  refresh notices (your downloaded copy is kept); and downloads whose file is gone are marked **File missing**.
  Episodes that only aged out of a feed that lists recent episodes aren't counted as deleted. The **All
  Episodes** view's Missing filter covers every podcast. Long lists build as you scroll, so even podcasts with
  thousands of episodes open in under a second.
- **Search Archives** (next to the Missing filter) looks for copies of those episodes in free public archives: old
  copies of the podcast's feed in the [Wayback Machine](https://web.archive.org) (which also reveal deleted
  episodes that had no number), the [Internet Archive](https://archive.org)'s recordings, and audio the Wayback
  Machine saved. Every match is checked for working audio, then listed with tick boxes: **Add and Download**, or
  **Add Only**. Added episodes take their place in the list marked **Recovered**, and no longer count as missing.
  Numbers the podcast seems never to have used (a feed copy from that time goes straight past them) are marked
  **Never published?** and aren't counted. For the rest, the globe button searches the web. A search runs in the
  background and can take several minutes for a big show. It sends the podcast's name, its feed address and the
  missing episodes' audio links to archive.org, and nothing else about you or your library.
- Import local audio/video files into shows of your own. Files stay where they are on disk.
- Per-episode notes, a library-wide episode search, and **quote search across every transcript in your library**.
  Results have no cap: best matches come first, and more load automatically as you scroll until the end. A few
  matching episodes are listed above the quotes (**Show all** for the rest). The current show and the
  **All / Downloaded** switch narrow the quotes too.
  Click a result to open the episode with that line already selected as a clip.
- A list of every clip you've exported or marked, so you can re-open, re-export or find the file.

**Clip editor**
- Plays any file ffmpeg can read, with video preview or cover art.
- Zoomable waveform timeline. Click to seek, drag to select a clip, drag the IN/OUT handles, and click the overview
  strip to jump.
- Frame-precise IN/OUT. Type a time (`12:34.5`, `1:02:03`, `754s`), set it at the playhead (`I`/`O`), or nudge it
  by 0.1 s.
- Preview exactly the clip (`P`).
- Transcript panel that follows playback. Search for a quote (it can span several lines), click a line to jump
  there, and select lines and press **Clip Selected Lines** (or Enter) to turn them into a clip, with a little
  lead-in and tail.
- Save markers while you listen and export them later.

**Export formats**

| Preset | Output |
|---|---|
| Vertical 9:16 | 1080×1920 MP4 (Reels, TikTok, Shorts) |
| Square 1:1 | 1080×1080 MP4 |
| Landscape 16:9 | 1920×1080 MP4 |
| Same shape as source | MP4 at the source's size |
| Audio only | M4A (AAC) or WAV. MP3 also appears if your ffmpeg has `libmp3lame` |
| Exact copy | No re-encode, very fast, but cuts snap to keyframes |

- Video sources can be framed three ways: **Fit, blurred background**; **Fill frame (crop edges)**; or **Fit,
  black bars**.
- **Audio-only sources become "audiograms"**: the cover art over a blurred backdrop, an animated waveform, the
  headline and show name, and captions.
- Options: headline on video, burned-in captions (short, social-style lines), loudness normalization to -16 LUFS,
  fade in/out, and an optional `.srt` file written next to the clip.

**Transcripts.** Three ways to get one:
1. **Fetch from the feed.** Many shows publish transcripts via the Podcasting 2.0 `<podcast:transcript>` tag.
   Podsnip reads SRT, WebVTT and JSON (word-level JSON is merged into readable lines).
2. **Import** an `.srt` / `.vtt` / `.json` file.
3. **Transcribe automatically**, offline, with faster-whisper or whisper.cpp if you install one (see below).

## Requirements

- Python 3.10+ with PyGObject
- GTK 4.10+, libadwaita 1.5+, GStreamer 1.x base plugins (used only to output sound)
- ffmpeg + ffprobe. For the best results build it with x264, libass, freetype and fontconfig.

On Gentoo:

```bash
emerge --ask media-video/ffmpeg dev-python/pygobject gui-libs/libadwaita media-libs/gst-plugins-base media-libs/gst-plugins-good
```

(For ffmpeg, the USE flags `x264 libass truetype fontconfig` enable H.264 output, captions and text overlays.
Add `mp3` / `lame` if you want MP3 export.)

No extra GStreamer codec plugins are needed: ffmpeg does all the decoding, so anything ffmpeg can play,
Podsnip can play and clip.

## Run

```bash
./bin/podsnip                      # start the app
./bin/podsnip episode.mp3          # start and open a file straight in the editor
```

To add it to your app menu (under Multimedia) and put `podsnip` on your PATH (per-user, no root):

```bash
./install.sh
```

This copies the app to `~/.local/share/podsnip/app`, so the installed version doesn't depend on this folder. Run
`./install.sh` again after changing the source to update it. `./install.sh --uninstall` (or
`~/.local/share/podsnip/app/install.sh --uninstall`) removes the app, menu entry, launcher and icon again; your
library, downloads and clips are kept.

The menu entry doesn't register Podsnip for any file types, so it never takes over opening your audio or video
files. To clip a file, drag it onto the window or use **Open With → Podsnip** if you add it there yourself.

You can also drag files onto the window, or use **+ → Open a File to Clip…** (Ctrl+O).

## Keyboard shortcuts (editor)

| Keys | Action |
|---|---|
| Space / K | Play / pause |
| I / O | Set IN / OUT at the playhead |
| P | Preview the clip |
| [ / ] | Jump to IN / OUT |
| ← / → | Seek 1 s (Shift: 5 s) |
| , / . | Step 0.1 s |
| J / L | Seek 5 s |
| + / − / 0 | Zoom the timeline in / out / to the whole episode |
| Esc | Clear the selection |
| Enter | Clip the selected transcript lines |
| Ctrl+F | Find a quote |
| Ctrl+S | Save marker |
| Ctrl+E | Export |

Scroll on the waveform to zoom; Shift+scroll to pan.

## Command line

The same export engine is scriptable:

```bash
podsnip clip episode.mp3 --start 12:30 --end 13:05 --preset vertical \
    --title "Why most clips fail" --transcript episode.srt -o clip.mp4
```

Run `podsnip clip --help` for all options (`--duration 45s`, `--framing crop`, `--srt`, `--no-normalize`, …).

## Automatic transcription (optional)

faster-whisper runs locally on your CPU. Install it into a private environment that the launcher picks up
automatically:

```bash
python3 -m venv --system-site-packages ~/.local/share/podsnip/venv
```

```bash
~/.local/share/podsnip/venv/bin/pip install faster-whisper
```

Restart Podsnip, then use **Editor → Transcript → Transcribe Automatically** for one episode, or
**Library → Downloaded → Transcribe All** to work through every downloaded episode that doesn't have a transcript
yet. Transcribe All runs one episode at a time in the background (you can keep clipping meanwhile), keeps the
speech model loaded between episodes, uses the publisher's own transcript instead when the feed provides one, and
keeps the computer from going to sleep until it's done. **Stop** keeps everything finished so far. Transcription
runs at a lower CPU priority, so the window stays quick while it works. If you close Podsnip during Transcribe All,
it carries on the next time you open it (a message offers **Stop**), and an episode that was part-way through,
including one being transcribed in the Editor, continues from where it stopped rather than from the beginning
(with the faster-whisper engine; progress is saved every 20 seconds, and an episode starts over if you've
changed the model or the file since). Choose the model size in Preferences. Each model downloads once, the first time you use it, into `~/.cache/huggingface/`. Measured on a
4-core CPU:

| Model | Download | Speed | 1-hour episode |
|---|---|---|---|
| `base` (default) | ~140 MB | ~7.7× real time | ~8 min |
| `small` | ~480 MB | ~2.6× real time | ~23 min |

`base` is accurate enough for finding quotes. Try `small` or `medium` if captions need fewer mistakes.
Podsnip decodes the audio itself with ffmpeg, so transcription works on any file it can play.

Alternatively, build [whisper.cpp](https://github.com/ggml-org/whisper.cpp), put `whisper-cli` on your PATH, and
pick a `ggml-*.bin` model under Preferences → Transcription.

## Where things live

| What | Where |
|---|---|
| Library database | `~/.local/share/podsnip/library.db` (SQLite) |
| Downloaded episodes | `~/.local/share/podsnip/media/` (changeable in Preferences) |
| Exported clips | `~/Videos/Podsnip/` (changeable in Preferences) |
| Waveform and artwork cache | `~/.cache/podsnip/` (safe to delete) |
| Settings | `~/.config/podsnip/settings.json` |

Set `PODSNIP_HOME=/some/dir` to keep everything in one separate folder (handy for testing).

## Development

```bash
python3 -m unittest discover -s tests
```

The tests cover time parsing, feed parsing, transcripts and caption generation, and the catalog database. They
also export a real clip in every preset and framing, using media generated on the fly with ffmpeg. Set
`PODSNIP_AUDIO_SINK="fakesink sync=true"` to run the app without sound.

Layout:

```
podsnip/
  app.py         window, dialogs, downloads, feed sync, imports
  ui/editor.py   clip editor (preview, transport, range, transcript, export)
  ui/timeline.py waveform timeline widget
  ui/library.py  shows, episodes, quote search
  ui/clips.py    all clips
  ui/finder.py   Search Archives: progress and results
  player.py      playback: ffmpeg decode + GStreamer audio clock
  clipper.py     export presets → ffmpeg filter graphs
  transcript.py  SRT/VTT/JSON parsing, quote search, captions, whisper backends
  feeds.py       RSS parsing and downloads
  missing.py     gaps in episode numbering, deleted and lost episodes
  archives.py    finds missing episodes in the Internet Archive and Wayback Machine
  media.py       ffprobe, waveform peaks, frames, cover art
  db.py          SQLite catalog with full-text transcript search
  cli.py         command-line clipping
```

## Known limitations

- Episodes are downloaded before clipping; there is no streaming playback.
- Seeking restarts the decoders (about 0.1–0.3 s). Scrubbing shows still frames rather than continuous audio.
- Automatic transcription is tested with faster-whisper. The whisper.cpp and OpenAI Whisper options are written
  against those tools' documented interfaces but haven't been run.
