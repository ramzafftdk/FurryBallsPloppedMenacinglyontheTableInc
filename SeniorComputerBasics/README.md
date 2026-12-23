# Computer Basics

A calm, offline Windows app that teaches seniors computer basics and scam safety.
It has 56 short lessons, read aloud, with big buttons and practice on the real computer
where that is safe. The safety rule is **STOP** (Stop, Tell [helper], Only after [helper] checks, Patience).
It is always shown spelled out and is repeated throughout the app with the helper's name and phone number.
The home screen is four big squares: Continue, Learn the basics, Stay safe, and Something looks wrong.
Menus use the same squares. "Learn the basics" shows its four topics on one page. Each topic, Stay safe and the
quick fixes then show their lessons four to a page, moving left and right with big ◀ ▶ buttons, the mouse
wheel or the arrow keys. Every screen has a "How to get around" key along the bottom that explains its buttons.

The curriculum lives in the Claude Doc "Senior Computer Basics Curriculum":
https://claude.ai/artifact/QCj57PVP8S6MREJK5JnUDZ

## Install on Windows

Download `ComputerBasics-Setup-<version>.exe` from the
[Releases page](https://github.com/ramzafftdk/FurryBallsPloppedMenacinglyontheTableInc/releases) and open it.
It installs for the current Windows user (no administrator password) and adds a desktop icon.
Windows may say "Windows protected your PC" because the installer isn't signed: click **More info**, then **Run anyway**.

The installer is built on GitHub with `packaging/build-windows.ps1` (PyInstaller, then Inno Setup) every time this
folder changes. To build it yourself on Windows, install Python 3.12+ and Inno Setup 6, run
`python -m pip install -e . pyinstaller`, then `packaging\build-windows.ps1`.

## Run it from the source code

- Double-click **Computer Basics.lnk** in this folder, or run:
  `.venv\Scripts\pythonw.exe -I -X utf8 -m computer_basics`
- The first launch opens **helper setup**. It asks one question per screen, then shows a summary with a
  Change button next to each answer. The helper can come back later with the small "For helpers" link on the
  home screen, or with Ctrl+Shift+H. That opens the same summary.
- Every third launch, if they've finished any safety lessons, the app opens with one quick reminder question.

Settings and progress are saved to `%LOCALAPPDATA%\ComputerBasics\state.json`, on this computer only.
Nothing is sent anywhere, and the app needs no internet connection.

## How it's built

- Python 3.12 + PySide6 (Essentials). Read-aloud uses the voice built into Windows (SAPI, via `comtypes`).
  Sounds play through `winsound`. Process checks use `psutil`.
- `docs/curriculum.md` is the doc exported as Markdown. `scripts/import_curriculum.py` turns it into
  `src/computer_basics/content/lessons.json`.
- `content/extras.json` is written by hand. It holds the practice activities, the wrong answers for each
  quick question, wording fixes for steps that read badly aloud, Settings buttons, hardware requirements
  and the recommended lesson order.
- `system_info.py` makes read-only checks: Windows 10 or 11, battery, screens, printers, camera, Wi-Fi,
  Bluetooth, keyboard layout and default browser. Lessons for hardware this computer lacks are hidden.
- The practice activities are in `activities/`. They include mouse games, typing, a practice form,
  the rule choice, scam scenes, an inbox to sort, a pretend browser and email, practice windows, a
  full-screen fake warning (closed with Alt+F4), flash-drive detection, and Calculator, Task Manager
  and Camera checks.

## Update the lessons after editing the doc

1. Export the doc as Markdown and save it over `docs\curriculum.md`. The `scripts\save_export.py` script
   decodes a Claude Docs export result straight into that file.
2. `.venv\Scripts\python.exe -I -X utf8 scripts\import_curriculum.py docs\curriculum.md`
3. If you added a lesson, add its entry to `content\extras.json`. The tests list anything missing.

## Tests and screenshots

- `.venv\Scripts\python.exe -I -X utf8 -m pytest -q` runs 48 tests. They run offscreen and silent,
  in a throwaway folder, so they never touch the real Pictures or Downloads folders.
- Render every screen to PNG files (offscreen) by setting `QT_QPA_PLATFORM=offscreen`, `COMPUTER_BASICS_NO_SPEECH=1`
  and a throwaway `COMPUTER_BASICS_DATA` and `COMPUTER_BASICS_USERDIRS`, then running
  `.venv\Scripts\python.exe -I -X utf8 -m computer_basics --screenshots OUTDIR`.

## Known gaps

- Lessons use icons and pretend screens. They don't yet use real screenshots of Windows 10 and 11.
- Fraud-reporting presets (US, Canada, Australia, UK) must be checked before anyone relies on them. They appear
  on the doc's "Check before final content" list with the other Windows details to confirm on real machines.
- Camera detection also counts "Imaging" devices, so some scanners may show the camera lessons.
- The installer isn't code-signed, so Windows shows "Windows protected your PC" the first time it's opened
  (More info, then Run anyway). Signing needs a paid code-signing certificate.
- Nobody has clicked through it on screen yet, and a senior hasn't tried it. Do that before changing more.
