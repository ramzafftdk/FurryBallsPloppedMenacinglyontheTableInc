# Android Games

Three small games for Android phones and tablets. Each one is a single screen, works offline,
has no ads, asks for no permissions and is about 30 KB.

| Game | How to play | Download |
|---|---|---|
| **Slide Puzzle** | Put the numbered tiles back in order. Tap any tile in line with the gap to slide it (and the tiles between) along. Play on 3 × 3 or 4 × 4. | [slide.apk](apk/slide.apk) |
| **Block Dodge** | Drag left and right to keep your square out of the way of falling blocks. Every block you dodge scores a point, and it keeps getting faster. | [dodge.apk](apk/dodge.apk) |
| **Memory Pairs** | Turn over two cards at a time and find all eight pairs in as few moves as you can. Each picture is a different shape and colour. | [pairs.apk](apk/pairs.apk) |

Each game remembers your best score. They need Android 8.0 or newer.

## Install

1. On your phone, open the APK link above and download it.
2. Open the downloaded file. If Android asks, allow your browser or Files app to install apps.
3. Tap **Install**.

The APKs are signed with a development key. If you build the games yourself, uninstall these
versions first, because Android only updates an app signed with the same key.

## Build them yourself

You need JDK 17 or newer and the Android SDK.

```bash
./build-apks.sh
```

That builds all three games, runs their tests and Android's lint checks, and copies the APKs to `apk/`.

## How it's made

Plain Kotlin and Android's own drawing tools: no libraries, no game engine.

- `common/`: the code the games share (screen-edge handling, buttons, colours, best scores)
- `slide/`, `dodge/`, `pairs/`: one folder per game. The rules live in `SlideBoard.kt`, `DodgeWorld.kt`
  and `PairsGame.kt`, separate from the drawing, so they have unit tests in each game's `src/test`.

## License

MIT: see [LICENSE](LICENSE).
