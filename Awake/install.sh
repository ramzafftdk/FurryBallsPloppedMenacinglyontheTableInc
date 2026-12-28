#!/bin/sh
# Installs Awake for the current user (no root needed).
set -e
here=$(cd "$(dirname "$0")" && pwd)
share="${XDG_DATA_HOME:-$HOME/.local/share}"
mkdir -p "$HOME/.local/bin" "$share/awake/icons" "$share/applications"
install -m 755 "$here/awake.py" "$share/awake/awake.py"
install -m 644 "$here"/icons/*.svg "$share/awake/icons/"
ln -sf "$share/awake/awake.py" "$HOME/.local/bin/awake"
cat > "$share/applications/awake.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=Awake
GenericName=Keep Screen On
Comment=Keep the screen on and fully lit (like Caffeine)
Exec=$HOME/.local/bin/awake
Icon=$share/awake/icons/awake-on.svg
Categories=Utility;
Keywords=caffeine;screensaver;sleep;dim;inhibit;
StartupNotify=false
DESK
echo "Installed. Run 'awake' or find Awake in your applications menu."
