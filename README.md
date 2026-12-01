# Musikecke

A small YouTube Music player for KDE Plasma (Wayland). It sits on the desktop as a card (cover,
title, buttons, timeline) and uses mpv for audio only. Built as a lighter replacement for an
Electron-based player.

![The player card with the library open next to it](docs/screenshot.png)

## Features

- Search, your playlists, liked songs and history from your YouTube Music account
- Clicking a track plays the list from there; clicking a search result starts a matching radio
- Clicking the artist opens the whole album
- Next and previous tracks are preloaded, so switching takes about 0.2 s
- Pin: the card floats above all windows, e.g. your browser
- Media keys, headset buttons and the Plasma media widget work (via mpv-mpris)
- English and German interface, switchable in the library (DE | EN)

## Requirements

- KDE Plasma on Wayland (the card is a layer-shell surface via layer-shell-qt)
- A browser logged in to [music.youtube.com](https://music.youtube.com) (default: Chromium)
- Python 3, PyQt6, layer-shell-qt, mpv, python-mpv, yt-dlp, deno, ytmusicapi, optionally mpv-mpris

On Arch Linux:

```bash
sudo pacman -S python-pyqt6 layer-shell-qt mpv python-mpv mpv-mpris yt-dlp deno python-ytmusicapi
```

Only tested on Arch (CachyOS) with Plasma 6.

## Running

```bash
python3 musikecke.py
```

Start automatically at login:

```bash
./install.sh
```

Click "Choose music" or ⋮ to open the library. Drag the card anywhere; its position is saved.

## Settings

| Environment variable | Meaning | Default |
|---|---|---|
| `MUSIKECKE_BROWSER` | Browser holding your YouTube login (name as in `yt-dlp --cookies-from-browser`) | `chromium` |
| `MUSIKECKE_SCREEN` | Screen the card lives on | `DP-1`, otherwise the first |
| `MUSIKECKE_LANG` | Interface language, `en` or `de` (the DE \| EN switch in the library overrides it) | system language |

## Login and data

Musikecke reads your YouTube cookies from your browser when needed and sends them only to
YouTube. It never writes them to disk. Playback goes through yt-dlp, which is against YouTube's
terms of service; use it at your own risk.

## Limits

- KDE Plasma on Wayland only; other desktops and X11 don't work
- The first track after a click takes about 3 s while yt-dlp fetches its address
- When YouTube changes something, updating yt-dlp usually fixes it
- Without YouTube Premium, YouTube may ask for a few seconds of waiting before a track

## Tests

```bash
python3 -m unittest                                 # offline
MUSIKECKE_LIVE=1 python3 -m unittest test_player    # really queries YouTube
```

## License

GPL-3.0-or-later, see [LICENSE](LICENSE).

The screenshot shows music by Kevin MacLeod ([incompetech.com](https://incompetech.com)),
licensed under Creative Commons Attribution.
