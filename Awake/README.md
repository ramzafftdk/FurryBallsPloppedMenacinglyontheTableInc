# Awake

A Caffeine-style tray toggle for Linux. Click the coffee cup in your panel and the screen stays on and fully lit: no dimming, no screensaver, no blanking. Click it again and your normal power settings come back.

Made for XFCE on X11, and it also talks to the standard screensaver and power-management services other desktops use.

## Features

- **One click** on the tray icon turns it on or off. Full steaming cup = on, grey empty cup = off.
- **Timers** from the right-click menu: 15 min, 30 min, 1, 2 or 4 hours.
- **Auto-on for apps**: stays on by itself while a watched program is running (Stremio by default). Add others, like `mpv` or `vlc`, with *Edit watched apps…*.
- **Start at login** option in the menu.
- Running `awake` again toggles it, so it can go on a keyboard shortcut. `awake --on` and `awake --off` force a state.

## How it works

While on, Awake:

1. Asks the screensaver and power manager not to idle (the same request video players make), over D-Bus.
2. Switches xfce4-power-manager into presentation mode.
3. Turns off X11 screen blanking and DPMS.
4. Tells the screensaver there's user activity every 30 seconds, as a backup.

Turning it off puts every setting back as it was. If Awake ever crashes while on, it restores them the next time it starts.

## Install

Needs Python 3 with PyGObject and GTK 3 (`dev-python/pygobject` on Gentoo, `python3-gi` on Debian/Ubuntu), and a panel with a system tray.

```sh
./install.sh
```

This installs for your user only (no root): the app goes in `~/.local/share/awake`, a launcher at `~/.local/bin/awake`, and **Awake** appears in your applications menu.

Settings are kept in `~/.config/awake/config.json`.
