#!/usr/bin/env bash
# Install Podsnip for the current user (no root needed). The app is copied, so the
# installed version keeps working even if this source folder is moved or deleted:
#   ~/.local/share/podsnip/app/        -> the app itself
#   ~/.local/bin/podsnip               -> command-line launcher
#   ~/.local/share/applications/...    -> app menu entry
#   ~/.local/share/icons/...           -> app icon
# Run it again after changing the source to update the installed copy.
# Run "./install.sh --uninstall" (or ~/.local/share/podsnip/app/install.sh --uninstall)
# to remove all of that again (your library, downloads, clips and the transcription
# environment are kept).
set -euo pipefail
HERE="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
APP_DIR="$DATA/podsnip/app"
BIN_DIR="$HOME/.local/bin"
APPS="$DATA/applications"
ICONS="$DATA/icons/hicolor/scalable/apps"

refresh_menus() {
  command -v update-desktop-database >/dev/null && update-desktop-database "$APPS" 2>/dev/null || true
  command -v gtk-update-icon-cache >/dev/null && [[ -f "$DATA/icons/hicolor/index.theme" ]] \
    && gtk-update-icon-cache -q -t "$DATA/icons/hicolor" || true
}

if [[ "${1:-}" == "--uninstall" ]]; then
  if [[ "$(readlink -f "$BIN_DIR/podsnip" 2>/dev/null)" == "$APP_DIR/bin/podsnip" || \
        "$(readlink -f "$BIN_DIR/podsnip" 2>/dev/null)" == "$HERE/bin/podsnip" ]]; then
    rm -f "$BIN_DIR/podsnip"
  fi
  rm -f "$APPS/local.Podsnip.desktop" "$ICONS/local.Podsnip.svg"
  rm -rf "$APP_DIR"
  refresh_menus
  echo "Removed Podsnip's menu entry, launcher and icon. Your library, downloads and clips were kept."
  exit 0
fi

missing=()
command -v ffmpeg  >/dev/null || missing+=("ffmpeg")
command -v ffprobe >/dev/null || missing+=("ffprobe")
python3 - <<'PY' || missing+=("PyGObject with GTK 4, libadwaita 1.5+ and GStreamer 1.0")
import gi
gi.require_version("Gtk", "4.0"); gi.require_version("Adw", "1"); gi.require_version("Gst", "1.0")
from gi.repository import Adw, Gst, Gtk
assert (Adw.get_major_version(), Adw.get_minor_version()) >= (1, 5)
PY
if (( ${#missing[@]} )); then
  echo "Missing: ${missing[*]}" >&2
  echo "On Gentoo: emerge --ask media-video/ffmpeg dev-python/pygobject gui-libs/libadwaita media-libs/gst-plugins-base media-libs/gst-plugins-good" >&2
  exit 1
fi

mkdir -p "$DATA/podsnip" "$BIN_DIR" "$APPS" "$ICONS"
if [[ "$HERE" != "$APP_DIR" ]]; then
  stage="$(mktemp -d "$DATA/podsnip/.app-new.XXXXXX")"
  cp -r "$HERE/podsnip" "$HERE/bin" "$HERE/packaging" "$stage/"
  cp "$HERE/install.sh" "$stage/"                   # so it can be uninstalled without this folder
  if [[ -f "$HERE/README.md" ]]; then cp "$HERE/README.md" "$stage/"; fi
  find "$stage" -name __pycache__ -type d -prune -exec rm -rf {} +
  chmod 755 "$stage" "$stage/bin/podsnip"
  rm -rf "$APP_DIR"
  mv "$stage" "$APP_DIR"
fi
ln -sfn "$APP_DIR/bin/podsnip" "$BIN_DIR/podsnip"
install -m 644 "$APP_DIR/packaging/local.Podsnip.svg" "$ICONS/local.Podsnip.svg"
sed "s|@BIN@|$APP_DIR/bin/podsnip|" "$APP_DIR/packaging/local.Podsnip.desktop.in" > "$APPS/local.Podsnip.desktop"
refresh_menus
echo "Installed Podsnip. Start it from your app menu (Multimedia), or run: podsnip"
case ":$PATH:" in *":$BIN_DIR:"*) ;; *) echo "Note: $BIN_DIR is not on your PATH, so use the app menu." ;; esac
