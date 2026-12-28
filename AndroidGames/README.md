# Android Games

Seven small games for Android phones and tablets. Each one is a single screen, works offline,
has no ads, asks for no permissions and is under 50 KB.

| Game | How to play | Download |
|---|---|---|
| **Slide Puzzle** | Put the numbered tiles back in order. Tap any tile in line with the gap to slide it (and the tiles between) along. Play on 3 × 3 or 4 × 4. | [slide.apk](apk/slide.apk) |
| **Block Dodge** | Drag left and right to keep your square out of the way of falling blocks. Every block you dodge scores a point, and it keeps getting faster. | [dodge.apk](apk/dodge.apk) |
| **Memory Pairs** | Turn over two cards at a time and find all eight pairs in as few moves as you can. Each picture is a different shape and colour. | [pairs.apk](apk/pairs.apk) |
| **Chess** | Play White against the phone (easy or hard), or pass the phone between two players. Tap a piece, then where it should go. Castling, en passant, promotion and the draw rules are all there, and Undo takes a move back. | [chess.apk](apk/chess.apk) |
| **Checkers** | Play Red against the phone (easy or hard) or another person. Standard rules: jumping is compulsory, a run of jumps is one move, and men that reach the far side become kings. | [checkers.apk](apk/checkers.apk) |
| **Sudoku** | Fill the grid so every row, column and box has 1 to 9. A new puzzle every time, each with exactly one answer, in easy, medium or hard. Pencil notes, undo, and numbers that clash turn red. | [sudoku.apk](apk/sudoku.apk) |
| **Word Search** | Find the hidden words by dragging from the first letter to the last. 113 numbered puzzles, each with its own theme (birds, capital cities, desserts, dances and more), played in a shuffled order with no repeats until you've seen them all. Easy hides words across, down and diagonally; hard uses a bigger grid with words in any direction, backwards too. | [wordsearch.apk](apk/wordsearch.apk) |

Each game remembers your best score, best time or wins against the phone. They need Android 8.0 or newer.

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

That builds all seven games, runs their tests and Android's lint checks, and copies the APKs to `apk/`.

## How it's made

Plain Kotlin and Android's own drawing tools: no libraries, no game engine.

- `common/`: the code the games share (screen-edge handling, buttons, colours, best scores, timer)
- `slide/`, `dodge/`, `pairs/`, `chess/`, `checkers/`, `sudoku/`, `wordsearch/`: one folder per game.
  The rules live apart from the drawing (`SlideBoard.kt`, `DodgeWorld.kt`, `PairsGame.kt`, `Chess.kt`,
  `Checkers.kt`, `Sudoku.kt`, `WordSearch.kt`), so they have unit tests in each game's `src/test`.
- The phone's chess and checkers players (`ChessAi.kt`, `CheckersAi.kt`) look a few moves ahead with an
  alpha-beta search. The chess and checkers move generators are checked against the standard published
  move counts ("perft") for several test positions.

## License

MIT: see [LICENSE](LICENSE).
