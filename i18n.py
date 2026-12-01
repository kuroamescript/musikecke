"""Texte der Oberfläche auf Englisch und Deutsch.

Sprache = Systemsprache (Deutsch bei de_*, sonst Englisch); MUSIKECKE_LANG=de|en legt sie fest.
QML bekommt das Wörterbuch der gewählten Sprache als `tr` (z. B. `tr.nothingPlaying`).
"""
import os

from PyQt6.QtCore import QLocale

TEXTS = {
    "en": {
        "nothingPlaying": "Nothing playing",
        "chooseMusic": "Choose music",
        "play": "Play",
        "pause": "Pause",
        "previous": "Previous track",
        "next": "Next track",
        "mute": "Mute",
        "unmute": "Unmute",
        "pin": "Keep above all windows",
        "unpin": "Stop keeping above windows",
        "openLibrary": "Open library",
        "closeLibrary": "Close library",
        "loading": "Loading …",
        "searchPlaceholder": "Search songs, artists, albums …",
        "tabs": ["Search", "Playlists", "Liked songs", "History"],
        "back": "‹ Back",
        "playingNow": "♪ playing",
        "paused": "paused",
        "unplayable": "Can't be played, skipped",
        "nothingFound": "Nothing found.",
        "error": "Error: {}",
        "unknown": "unknown",
    },
    "de": {
        "nothingPlaying": "Nichts läuft",
        "chooseMusic": "Musik auswählen",
        "play": "Abspielen",
        "pause": "Pause",
        "previous": "Vorheriges Lied",
        "next": "Nächstes Lied",
        "mute": "Stumm",
        "unmute": "Ton an",
        "pin": "Über allen Fenstern anheften",
        "unpin": "Nicht mehr über Fenstern zeigen",
        "openLibrary": "Bibliothek öffnen",
        "closeLibrary": "Bibliothek schließen",
        "loading": "Lädt …",
        "searchPlaceholder": "Lied, Künstler, Album suchen …",
        "tabs": ["Suche", "Playlists", "Lieblingssongs", "Verlauf"],
        "back": "‹ Zurück",
        "playingNow": "♪ läuft",
        "paused": "pausiert",
        "unplayable": "Nicht abspielbar, übersprungen",
        "nothingFound": "Nichts gefunden.",
        "error": "Fehler: {}",
        "unknown": "unbekannt",
    },
}


def language(env=None, system=None):
    lang = (os.environ if env is None else env).get("MUSIKECKE_LANG") or system or QLocale.system().name()
    return "de" if lang.lower().startswith("de") else "en"


TEXT = TEXTS[language()]
