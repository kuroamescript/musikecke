#!/bin/sh
# Richtet den Autostart der Musikecke ein (Sets up autostart).
# Der Pfad wird hier fest eingetragen, weil der systemd-Autostart von KDE $HOME in Exec nicht auflöst.
set -eu

dir=$(cd "$(dirname "$0")" && pwd)
case "$dir" in
    *[\"\`\$\\]*) echo "Pfad enthält Sonderzeichen, bitte den Ordner umbenennen: $dir" >&2; exit 1 ;;
esac

target="${XDG_CONFIG_HOME:-$HOME/.config}/autostart/musikecke.desktop"
mkdir -p "$(dirname "$target")"
cat > "$target" <<EOF
[Desktop Entry]
Type=Application
Name=Musikecke
Comment=YouTube Music player card on the desktop
Comment[de]=YouTube-Music-Player als Karte auf dem Desktop
Exec=python3 "$dir/musikecke.py"
Icon=audio-x-generic
X-KDE-autostart-phase=2
NoDisplay=true
EOF
echo "Autostart eingerichtet / autostart set up: $target"
echo "Jetzt starten / start now: python3 \"$dir/musikecke.py\""
