#!/bin/sh
# Sets up autostart for Musikecke.
# The path is written in literally because KDE's systemd autostart does not expand $HOME in Exec.
set -eu

dir=$(cd "$(dirname "$0")" && pwd)
case "$dir" in
    *[\"\`\$\\]*) echo "The path contains special characters, please rename the folder: $dir" >&2; exit 1 ;;
esac

target="${XDG_CONFIG_HOME:-$HOME/.config}/autostart/musikecke.desktop"
mkdir -p "$(dirname "$target")"
cat > "$target" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Musikecke
Comment=YouTube Music player card on the desktop
Comment[de]=YouTube-Music-Player als Karte auf dem Desktop
Exec=python3 "$dir/musikecke.py"
Icon=audio-x-generic
X-KDE-autostart-phase=2
NoDisplay=true
DESKTOP
echo "Autostart set up: $target"
echo "Start now: python3 \"$dir/musikecke.py\""
