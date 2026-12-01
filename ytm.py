"""YouTube Music: Anmeldung über die Browser-Cookies, Suche, Playlists, Lieblingssongs, Verlauf."""
import os
import re
import threading
from pathlib import Path

from PyQt6.QtCore import QObject, pyqtProperty, pyqtSignal, pyqtSlot

from i18n import TEXT

CACHE = Path.home() / ".cache" / "musikecke"
# Browser, in dem man bei YouTube Music angemeldet ist (Name wie bei yt-dlp --cookies-from-browser).
# Die Cookies werden bei Bedarf frisch gelesen und nie auf die Platte geschrieben: YouTube tauscht sie
# im laufenden Browser regelmäßig aus, eine einmal exportierte Kopie wird dann ungültig.
BROWSER = os.environ.get("MUSIKECKE_BROWSER", "chromium")


def cookie_header():
    """YouTube-Cookies aus dem Browser als Cookie-Header."""
    from yt_dlp.cookies import extract_cookies_from_browser
    return "; ".join(f"{c.name}={c.value}" for c in extract_cookies_from_browser(BROWSER) if _is_youtube(c.domain))


def _is_youtube(domain):
    d = domain.lstrip(".")
    return d == "youtube.com" or d.endswith(".youtube.com")  # nicht "notyoutube.com"


def big(url):
    return re.sub(r"=w\d+-h\d+", "=w400-h400", url)


def seconds(t):
    if t.get("duration_seconds"):
        return float(t["duration_seconds"])
    parts = (t.get("duration") or t.get("length") or "").split(":")
    try:
        return float(sum(int(p) * 60 ** i for i, p in enumerate(reversed(parts))))
    except ValueError:
        return 0.0


def track(t):
    """ytmusicapi-Lied → einheitliches dict für Player und QML."""
    thumbs = t.get("thumbnails") or t.get("thumbnail") or []
    album = t.get("album")
    return {
        "kind": "track",
        "videoId": t.get("videoId") or "",
        "title": t.get("title") or "",
        "artist": ", ".join(a["name"] for a in t.get("artists") or [] if a.get("name")),
        "album": album.get("name", "") if isinstance(album, dict) else (album or ""),
        "albumId": (album.get("id") or "") if isinstance(album, dict) else "",
        "cover": big(thumbs[-1]["url"]) if thumbs else "",
        "length": seconds(t),
    }


def playlist(p):
    thumbs = p.get("thumbnails") or []
    return {"kind": "playlist", "id": p.get("playlistId", ""), "title": p.get("title", ""),
            "artist": p.get("description") or str(p.get("count") or ""), "cover": big(thumbs[-1]["url"]) if thumbs else ""}


class Library(QObject):
    changed = pyqtSignal()
    _done = pyqtSignal(int, list, str, bool)

    def __init__(self):
        super().__init__()
        self._api = None
        self._items, self._status, self._radio, self._job, self._busy = [], "", False, 0, False
        self._lock = threading.Lock()
        self._done.connect(self._apply)

    items = pyqtProperty(list, lambda s: s._items, notify=changed)
    status = pyqtProperty(str, lambda s: s._status, notify=changed)
    busy = pyqtProperty(bool, lambda s: s._busy, notify=changed)
    radio = pyqtProperty(bool, lambda s: s._radio, notify=changed)  # Suchtreffer: Klick startet Radio

    def api(self):
        with self._lock:
            if self._api is None:
                from ytmusicapi import YTMusic
                # "authorization" nur damit ytmusicapi Browser-Anmeldung erkennt; es berechnet den Wert je Anfrage neu
                self._api = YTMusic(auth={"cookie": cookie_header(), "x-goog-authuser": "0",
                                          "authorization": "SAPISIDHASH 0", "origin": "https://music.youtube.com"})
            return self._api

    def _run(self, work, radio=False):
        self._job += 1
        job = self._job
        self._items, self._status, self._busy = [], TEXT["loading"], True
        self.changed.emit()

        def go():
            try:
                items, status = work(self.api()), ""
                if not items:
                    status = TEXT["nothingFound"]
            except Exception as e:  # Netz/Anmeldung kaputt: im Feld anzeigen statt abstürzen
                print("musikecke: library request failed:", repr(e), flush=True)
                with self._lock:
                    self._api = None  # nächster Abruf meldet sich mit frischen Browser-Cookies neu an
                items, status = [], TEXT["error"].format((str(e).splitlines() or [TEXT["unknown"]])[0][:120])
            self._done.emit(job, items, status, radio)
        threading.Thread(target=go, daemon=True).start()

    def _apply(self, job, items, status, radio):
        if job == self._job:  # nur das zuletzt angeforderte Ergebnis zeigen
            self._items, self._status, self._radio, self._busy = items, status, radio, False
            self.changed.emit()

    @pyqtSlot(str)
    def search(self, text):
        if text.strip():
            self._run(lambda api: [track(t) for t in api.search(text, filter="songs", limit=30) if t.get("videoId")], radio=True)

    @pyqtSlot()
    def clear(self):
        self._job += 1  # laufende Abrufe verwerfen
        self._items, self._status, self._radio, self._busy = [], "", False, False
        self.changed.emit()

    @pyqtSlot()
    def playlists(self):
        self._run(lambda api: [playlist(p) for p in api.get_library_playlists(limit=100)])

    @pyqtSlot(str)
    def openPlaylist(self, pid):
        self._run(lambda api: [track(t) for t in api.get_playlist(pid, limit=300)["tracks"] if t.get("videoId")])

    @pyqtSlot(str)
    def openAlbum(self, album_id):
        def work(api):
            a = api.get_album(album_id)
            thumbs = a.get("thumbnails") or []
            cover = big(thumbs[-1]["url"]) if thumbs else ""
            # Album-Lieder haben weder eigenes Cover noch Album-Verweis: vom Album übernehmen
            return [{**track(t), "cover": cover, "album": a.get("title", ""), "albumId": album_id}
                    for t in a["tracks"] if t.get("videoId")]
        self._run(work)

    @pyqtSlot()
    def likes(self):
        self._run(lambda api: [track(t) for t in api.get_liked_songs(limit=300)["tracks"] if t.get("videoId")])

    @pyqtSlot()
    def history(self):
        self._run(lambda api: [track(t) for t in api.get_history() if t.get("videoId")])

    def radio_after(self, video_id):
        """Radio-Fortsetzung ab einem Lied (blockierend, im Hintergrund-Thread aufrufen)."""
        data = self.api().get_watch_playlist(videoId=video_id, radio=True, limit=30)
        return [track(t) for t in data["tracks"] if t.get("videoId")]
