"""Eigener Player: YouTube-Music-Lieder über libmpv (nur Ton).

Die Warteschlange (`_queue`) und die mpv-Playlist sind deckungsgleich: Eintrag i gehört zu Lied i.
Jeder Eintrag startet als YouTube-Seite (mpv kann sie zur Not selbst mit yt-dlp öffnen) und wird
gegen die direkte Audio-Adresse getauscht, sobald `stream.Resolver` sie geliefert hat.
mpv-mpris meldet den Player am System an (Medientasten, Headset, Sperrbildschirm, Maskottchen).

Alle Zustandsänderungen laufen im Qt-Hauptthread; Hintergrund-Threads melden sich nur per Signal.
"""
import ctypes
import ctypes.util
import locale
import threading
import time
from pathlib import Path

# libmpv global laden, sonst findet das mpv-mpris-Plugin die mpv-Funktionen nicht
ctypes.CDLL(ctypes.util.find_library("mpv"), mode=ctypes.RTLD_GLOBAL)
import mpv  # noqa: E402
from PyQt6.QtCore import QObject, QTimer, pyqtProperty, pyqtSignal, pyqtSlot  # noqa: E402

from i18n import TEXT  # noqa: E402
from stream import Resolver, watch_url  # noqa: E402
from ytm import BROWSER  # noqa: E402

MPRIS_PLUGIN = Path("/usr/lib/mpv-mpris/mpris.so")
URL_TTL = 5 * 3600  # YouTube-Adressen laufen nach ~6 h ab; mit Puffer neu holen


class Player(QObject):
    changed = pyqtSignal()
    positionChanged = pyqtSignal()
    volumeChanged = pyqtSignal()
    _more = pyqtSignal(int, list)       # Generation der Warteschlange, weitere Radio-Lieder
    _resolved = pyqtSignal(str, str)    # videoId, Audio-Adresse ("" = nicht auflösbar)
    _failed = pyqtSignal()

    def __init__(self, library, resolver=None):
        super().__init__()
        self._lib = library
        # Rückfall, wenn die eigene Auflösung scheitert: mpv öffnet die YouTube-Seite selbst
        opts = {"video": False, "ytdl": True, "ytdl_format": "bestaudio/best", "ytdl_raw_options": f"cookies-from-browser={BROWSER}",
                # Puffer für Ton statt Video (Standard 150 + 50 MiB): ein ganzes Lied (~20 MiB) passt weiter hinein
                "demuxer_max_bytes": "32MiB", "demuxer_max_back_bytes": "16MiB"}
        if MPRIS_PLUGIN.exists():
            opts["scripts"] = str(MPRIS_PLUGIN)
        locale.setlocale(locale.LC_NUMERIC, "C")  # libmpv verweigert sonst den Start (Qt setzt de_DE)
        self._mpv = mpv.MPV(**opts)

        self._queue, self._index, self._radio = [], -1, False
        self._generation, self._fetching = 0, False  # Generation: verwirft Radio-Ergebnisse alter Listen
        self._playing, self._loading, self._pos, self._volume, self._error = False, False, 0.0, None, ""
        self._pending = None            # videoId des gewählten Lieds, dessen Adresse noch geholt wird
        self._urls = {}                 # videoId → (Adresse, Zeitpunkt)
        self._resolving = set()         # videoIds, die gerade aufgelöst werden
        self._resolver = resolver or Resolver()

        self._more.connect(self._append)
        self._resolved.connect(self._on_resolved)
        self._failed.connect(self._on_failed)

        @self._mpv.event_callback("end-file")
        def _ended(event):  # läuft im mpv-Thread: nur das Signal schicken
            if event.data.reason == mpv.MpvEventEndFile.ERROR:
                self._failed.emit()
        QTimer(self, interval=200, timeout=self._poll).start()

    def shutdown(self):
        self._mpv.terminate()

    # ---------- Zustand für QML ----------
    def _cur(self, key, default=""):
        return self._queue[self._index][key] if 0 <= self._index < len(self._queue) else default

    available = pyqtProperty(bool, lambda s: 0 <= s._index < len(s._queue), notify=changed)
    playing = pyqtProperty(bool, lambda s: s._playing or s._pending is not None, notify=changed)
    loading = pyqtProperty(bool, lambda s: s._loading or s._pending is not None, notify=changed)  # gewählt, noch kein Ton
    error = pyqtProperty(str, lambda s: s._error, notify=changed)  # "" = alles gut
    title = pyqtProperty(str, lambda s: s._cur("title"), notify=changed)
    artist = pyqtProperty(str, lambda s: s._cur("artist"), notify=changed)
    album = pyqtProperty(str, lambda s: s._cur("album"), notify=changed)
    artUrl = pyqtProperty(str, lambda s: s._cur("cover"), notify=changed)
    videoId = pyqtProperty(str, lambda s: s._cur("videoId"), notify=changed)
    length = pyqtProperty(float, lambda s: s._cur("length", 0.0), notify=changed)
    position = pyqtProperty(float, lambda s: s._pos, notify=positionChanged)

    def _set_volume(self, v):
        v = max(0.0, min(100.0, float(v)))
        if v != self._mpv.volume:
            self._mpv.volume = v
            self._volume = v
            self.volumeChanged.emit()

    volume = pyqtProperty(float, lambda s: s._mpv.volume, _set_volume, notify=volumeChanged)  # 0–100

    def _poll(self):
        """mpv-Zustand übernehmen, auch Änderungen von außen (Liedende, Medientasten, Lautstärke)."""
        m = self._mpv
        if m.volume != self._volume:
            self._volume = m.volume
            self.volumeChanged.emit()
        if self._pending is not None:  # gewähltes Lied lädt noch: Anzeige bleibt beim neuen Titel
            return
        idx = m.playlist_pos if m.playlist_pos is not None else -1
        playing = idx >= 0 and not m.pause and not m.idle_active
        time_pos = m.time_pos
        loading = playing and time_pos is None
        if idx != self._index or playing != self._playing or loading != self._loading:
            new_track = idx != self._index
            self._index, self._playing, self._loading = idx, playing, loading
            self.changed.emit()
            if new_track:
                self._after_track_change()
        if self._error and time_pos:  # das nächste Lied spielt: Fehlermeldung hat sich erledigt
            self._error = ""
            self.changed.emit()
        pos = time_pos or 0.0
        if pos != self._pos:
            self._pos = pos
            self.positionChanged.emit()

    def _on_failed(self):
        # Kein Titel in der Meldung: mpv springt sofort weiter, der Index zeigt dann schon aufs nächste Lied
        self._error = TEXT["unplayable"]
        self.changed.emit()

    # ---------- Liedwechsel: ein Weg für Klick, Weiter, Zurück ----------
    def _jump(self, i):
        """Lied i starten. Ist seine Adresse noch nicht da, verstummt das alte Lied und die Anzeige
        zeigt das neue als ladend, bis `_on_resolved` es startet."""
        vid = self._queue[i]["videoId"]
        self._index, self._error, self._pos = i, "", 0.0
        self.positionChanged.emit()
        if self._fresh(vid):
            self._pending = None
            self._apply_urls()
            self._start(i)
        else:
            self._pending = vid
            self._mpv.pause = True
            self._resolving.add(vid)  # eilig, auch wenn es schon im Vorladen steckt: dort wartet es evtl. lange
            self._resolver.submit(vid, self._resolved.emit, urgent=True)
        self.changed.emit()

    def _start(self, i):
        hit = self._urls.get(self._queue[i]["videoId"])
        if hit and self._queue[i].get("url") != hit[0]:  # z. B. dasselbe Lied mit abgelaufener Adresse
            self._swap(i, hit)
        self._mpv.playlist_pos = i
        self._mpv.pause = False
        self._after_track_change()

    def _after_track_change(self):
        self._prefetch()
        self._maybe_more()

    # ---------- Adressen ----------
    def _fresh(self, vid):
        hit = self._urls.get(vid)
        return hit is not None and time.time() - hit[1] < URL_TTL

    def _prefetch(self):
        """Nachbarn vorab auflösen, damit Weiter und Zurück sofort gehen."""
        for i in (self._index + 1, self._index - 1):
            if 0 <= i < len(self._queue):
                self.warm(self._queue[i]["videoId"])

    @pyqtSlot(str)
    def warm(self, video_id):
        """Adresse im Hintergrund holen, z. B. wenn die Maus in der Bibliothek auf ein Lied zeigt."""
        if not self._fresh(video_id) and video_id not in self._resolving:
            self._resolving.add(video_id)
            self._resolver.submit(video_id, self._resolved.emit)

    def _on_resolved(self, vid, url):
        self._resolving.discard(vid)
        if url and not self._fresh(vid):  # bei doppelter Auflösung (eilig + Vorladen) gilt die erste
            now = time.time()
            self._urls = {k: v for k, v in self._urls.items() if now - v[1] < URL_TTL}
            self._urls[vid] = (url, now)
            self._apply_urls()
        if vid == self._pending:  # ohne Adresse bleibt der Eintrag die YouTube-Seite: mpv löst selbst auf
            self._pending = None
            self._start(self._index)
            self.changed.emit()

    def _apply_urls(self):
        """Bekannte Adressen in die mpv-Playlist eintragen, in einem Durchlauf und nur wo nötig.
        Das laufende Lied wird nie getauscht (mpv würde es neu starten)."""
        current = self._mpv.playlist_pos
        for i, t in enumerate(self._queue):
            hit = self._urls.get(t["videoId"])
            if hit and i != current and t.get("url") != hit[0]:
                self._swap(i, hit)

    def _swap(self, i, hit):
        t = self._queue[i]
        self._mpv.loadfile(hit[0], "insert-at", i, force_media_title=_title(t))
        self._mpv.playlist_remove(i + 1)  # Einfügen + Entfernen: Playlist bleibt deckungsgleich
        t["url"], t["url_at"] = hit

    def _current_expired(self):
        t = self._queue[self._index] if 0 <= self._index < len(self._queue) else {}
        return "url_at" in t and time.time() - t["url_at"] > URL_TTL

    # ---------- Warteschlange ----------
    def _load(self, tracks):
        for t in tracks:  # "append" reiht nur ein, gestartet wird über _jump/_start
            self._mpv.loadfile(watch_url(t["videoId"]), "append", force_media_title=_title(t))

    @pyqtSlot(list, int, bool)
    def play(self, items, index, radio):
        """Lied items[index] abspielen, danach die übrigen Lieder der Liste.
        radio=True: nur dieses Lied + passendes Radio danach."""
        if not 0 <= index < len(items) or items[index].get("kind") != "track":
            return
        chosen = dict(items[index])
        if radio:
            tracks, index = [chosen], 0
        else:
            index = sum(1 for t in items[:index] if t.get("kind") == "track")  # Index nach dem Filtern
            tracks = [dict(t) for t in items if t.get("kind") == "track"]
        print(f"musikecke: playing {len(tracks)} track(s) from #{index + 1}, radio={radio}", flush=True)
        self._queue, self._radio = tracks, radio
        self._generation += 1
        self._fetching = False
        self._mpv.stop()
        self._load(tracks)
        self._apply_urls()  # schon aufgelöste Lieder sofort direkt eintragen
        self._jump(index)

    def _maybe_more(self):
        """Am Ende einer Radio-Warteschlange: weitere Lieder holen."""
        if not self._radio or self._fetching or self._index < len(self._queue) - 2:
            return
        self._fetching = True
        generation, last = self._generation, self._queue[-1]["videoId"]
        known = {t["videoId"] for t in self._queue}

        def go():
            try:
                more = [t for t in self._lib.radio_after(last) if t["videoId"] not in known]
            except Exception as e:
                print("musikecke: radio not loaded:", repr(e), flush=True)
                more = []
            self._more.emit(generation, more)
        threading.Thread(target=go, daemon=True).start()

    def _append(self, generation, tracks):
        if generation != self._generation:  # inzwischen andere Liste gewählt: Radio gehört nicht dazu
            return
        self._fetching = False
        self._queue += tracks
        self._load(tracks)
        self._apply_urls()
        self._prefetch()

    # ---------- Tasten ----------
    def _seek(self, seconds):
        try:
            self._mpv.seek(seconds, "absolute")
        except SystemError:  # Lied lädt noch und ist nicht spulbar: Klick einfach ignorieren
            pass

    @pyqtSlot()
    def previous(self):
        if self._pending is None and ((self._mpv.time_pos or 0) > 3 or self._index <= 0):
            self._seek(0)
        elif self._index > 0:
            self._jump(self._index - 1)

    @pyqtSlot()
    def playPause(self):
        if self._pending is not None:  # lädt noch: Pause bricht das Laden ab
            self._pending = None
            self.changed.emit()
        elif self._mpv.pause and self._current_expired():  # nach langer Pause: Adresse neu holen
            self._jump(self._index)  # shortcut: beginnt das Lied von vorn; Stelle merken, falls es stört
        else:
            self._mpv.pause = not self._mpv.pause

    @pyqtSlot()
    def next(self):
        if self._index < len(self._queue) - 1:
            self._jump(self._index + 1)

    @pyqtSlot(float)
    def seek(self, seconds):
        if self.available and self._pending is None:
            self._seek(seconds)


def _title(t):
    """Titel für mpv-mpris (sonst stünde dort nur die Adresse); %Bytes%-Form, weil python-mpv
    Optionen mit Kommas trennt und Künstlerlisten Kommas enthalten."""
    name = f"{t['artist']} – {t['title']}"
    return f"%{len(name.encode())}%{name}"
