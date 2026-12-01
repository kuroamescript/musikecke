# Musikecke

[Deutsch](#deutsch) · [English](#english)

## Deutsch

Ein kleiner YouTube-Music-Player für KDE Plasma (Wayland). Er sitzt als Karte auf dem Desktop
(Cover, Titel, Tasten, Zeitleiste) und spielt mit mpv nur den Ton ab. Entstanden als Ersatz für
einen Electron-Player, der mir zu schwer war.

### Was er kann

- Suche, eigene Playlists, Lieblingssongs und Verlauf deines YouTube-Music-Kontos
- Klick auf ein Lied spielt die Liste ab dort; Klick auf einen Suchtreffer startet ein passendes Radio
- Klick auf den Künstler öffnet das ganze Album
- Nächstes und vorheriges Lied werden vorgeladen, der Wechsel dauert dann rund 0,2 s
- Anheften: die Karte schwebt über allen Fenstern, z. B. über dem Browser
- Medientasten, Headset-Tasten und das Plasma-Medien-Widget funktionieren (über mpv-mpris)
- Oberfläche auf Deutsch und Englisch, je nach Systemsprache

### Voraussetzungen

- KDE Plasma unter Wayland (die Karte ist eine Layer-Shell-Fläche über layer-shell-qt)
- Ein Browser, in dem du bei [music.youtube.com](https://music.youtube.com) angemeldet bist (Standard: Chromium)
- Python 3, PyQt6, layer-shell-qt, mpv, python-mpv, yt-dlp, deno, ytmusicapi, optional mpv-mpris

Unter Arch Linux:

```bash
sudo pacman -S python-pyqt6 layer-shell-qt mpv python-mpv mpv-mpris yt-dlp deno python-ytmusicapi
```

Getestet habe ich nur unter Arch (CachyOS) mit Plasma 6.

### Starten

```bash
python3 musikecke.py
```

Autostart beim Anmelden einrichten:

```bash
./install.sh
```

Klick auf „Musik auswählen“ oder auf ⋮ öffnet die Bibliothek. Die Karte lässt sich mit der Maus
verschieben, die Position wird gespeichert.

### Einstellungen

| Umgebungsvariable | Bedeutung | Standard |
|---|---|---|
| `MUSIKECKE_BROWSER` | Browser mit deiner YouTube-Anmeldung (Name wie bei `yt-dlp --cookies-from-browser`) | `chromium` |
| `MUSIKECKE_SCREEN` | Bildschirm, auf dem die Karte liegt | `DP-1`, sonst der erste |
| `MUSIKECKE_LANG` | Sprache der Oberfläche, `de` oder `en` | Systemsprache |

### Anmeldung und Daten

Die Musikecke liest die YouTube-Cookies bei Bedarf aus deinem Browser und schickt sie nur an
YouTube. Sie schreibt sie nicht auf die Festplatte. Abgespielt wird über yt-dlp. Das entspricht
nicht den Nutzungsbedingungen von YouTube; nutze es auf eigene Verantwortung.

### Grenzen

- Nur KDE Plasma unter Wayland; andere Desktops und X11 gehen nicht
- Das erste Lied nach einem Klick braucht etwa 3 s, weil yt-dlp die Adresse bei YouTube holt
- Ändert YouTube etwas, hilft meist ein Update von yt-dlp
- Ohne YouTube Premium kann YouTube vor einem Lied ein paar Sekunden Wartezeit verlangen

### Tests

```bash
python3 -m unittest              # ohne Netz
MUSIKECKE_LIVE=1 python3 -m unittest test_player   # fragt YouTube wirklich ab
```

### Lizenz

GPL-3.0-or-later, siehe [LICENSE](LICENSE).

## English

A small YouTube Music player for KDE Plasma (Wayland). It sits on the desktop as a card (cover,
title, buttons, timeline) and uses mpv for audio only.

### Features

- Search, your playlists, liked songs and history from your YouTube Music account
- Clicking a track plays the list from there; clicking a search result starts a matching radio
- Clicking the artist opens the whole album
- Next and previous tracks are preloaded, switching then takes about 0.2 s
- Pin: the card floats above all windows, e.g. your browser
- Media keys, headset buttons and the Plasma media widget work (via mpv-mpris)
- German and English interface, following the system language

### Requirements

- KDE Plasma on Wayland (the card is a layer-shell surface via layer-shell-qt)
- A browser logged in to [music.youtube.com](https://music.youtube.com) (default: Chromium)
- Python 3, PyQt6, layer-shell-qt, mpv, python-mpv, yt-dlp, deno, ytmusicapi, optionally mpv-mpris

On Arch Linux:

```bash
sudo pacman -S python-pyqt6 layer-shell-qt mpv python-mpv mpv-mpris yt-dlp deno python-ytmusicapi
```

Only tested on Arch (CachyOS) with Plasma 6.

### Running

```bash
python3 musikecke.py
```

Start automatically at login:

```bash
./install.sh
```

Click "Choose music" or ⋮ to open the library. Drag the card anywhere; its position is saved.

### Settings

| Environment variable | Meaning | Default |
|---|---|---|
| `MUSIKECKE_BROWSER` | Browser holding your YouTube login (name as in `yt-dlp --cookies-from-browser`) | `chromium` |
| `MUSIKECKE_SCREEN` | Screen the card lives on | `DP-1`, otherwise the first |
| `MUSIKECKE_LANG` | Interface language, `de` or `en` | system language |

### Login and data

Musikecke reads your YouTube cookies from your browser when needed and sends them only to
YouTube. It never writes them to disk. Playback goes through yt-dlp, which is against YouTube's
terms of service; use it at your own risk.

### Limits

- KDE Plasma on Wayland only; other desktops and X11 don't work
- The first track after a click takes about 3 s while yt-dlp fetches its address
- When YouTube changes something, updating yt-dlp usually fixes it
- Without YouTube Premium, YouTube may ask for a few seconds of waiting before a track

### Tests

```bash
python3 -m unittest              # offline
MUSIKECKE_LIVE=1 python3 -m unittest test_player   # really queries YouTube
```

### License

GPL-3.0-or-later, see [LICENSE](LICENSE).
