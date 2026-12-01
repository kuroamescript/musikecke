"""UI texts in English and German.

The language follows the system (German for de_*, English otherwise); MUSIKECKE_LANG=de|en
overrides it, and the DE | EN switch in the library changes it at runtime.
"""
import os

from PyQt6.QtCore import QObject, pyqtProperty, pyqtSignal, pyqtSlot, QLocale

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


# Texts of the current language. Updated in place on a switch, so Python code that imported it
# (player and library messages) always reads the current language.
TEXT = dict(TEXTS[language()])


class Language(QObject):
    """Current language for QML: `language.texts.nothingPlaying`, `language.set("en")`."""

    changed = pyqtSignal()

    def __init__(self):
        super().__init__()
        self._code = language()

    code = pyqtProperty(str, lambda s: s._code, notify=changed)
    texts = pyqtProperty("QVariantMap", lambda s: TEXT, notify=changed)

    @pyqtSlot(str)
    def set(self, code):
        if code in TEXTS and code != self._code:
            self._code = code
            TEXT.clear()
            TEXT.update(TEXTS[code])
            self.changed.emit()
