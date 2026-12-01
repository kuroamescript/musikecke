"""Audio-Adressen für YouTube-Music-Lieder: yt-dlp im eigenen Prozess, warm gehalten.

mpv könnte yt-dlp selbst starten, braucht dafür aber pro Lied einen neuen Prozess und fragt
mehrere YouTube-Clients ab (gemessen 5-19 s). Hier laufen dauerhafte Threads mit je einer
yt-dlp-Instanz und nur dem TV-Client (gemessen ~3 s, gleiche Premium-Qualität).
"""
import queue
import threading
import time

import yt_dlp

from ytm import BROWSER

OPTIONS = {
    "quiet": True,
    "no_warnings": True,
    "format": "bestaudio/best",
    "cookiesfrombrowser": (BROWSER,),  # frisch aus dem Browser, siehe ytm.BROWSER
    # ein Client ohne Webseite und Client-Konfiguration: spart drei Anfragen pro Lied
    "extractor_args": {"youtube": {"player_client": ["tv"], "player_skip": ["webpage", "configs"]}},
}
MAX_WAIT = 15  # Sekunden; ohne Premium verlangt YouTube vor manchen Liedern eine Werbe-Wartezeit


def watch_url(video_id):
    return f"https://music.youtube.com/watch?v={video_id}"


class Resolver:
    """Löst Video-IDs im Hintergrund auf und meldet done(video_id, url); url == "" heißt
    nicht auflösbar (der Aufrufer fällt dann auf mpvs eigenes yt-dlp zurück).

    Zwei Spuren: Eilige Aufträge (das gewählte Lied) haben einen eigenen Thread und warten nie
    hinter dem Vorladen. Vorladen nimmt den neuesten Auftrag zuerst, weil ältere (Maus schon
    weitergezogen) meist nicht mehr gebraucht werden.
    """

    def __init__(self):
        self._urgent = queue.Queue()
        self._background = queue.LifoQueue()
        for jobs in (self._urgent, self._background):
            threading.Thread(target=self._run, args=(jobs,), daemon=True).start()

    def submit(self, video_id, done, urgent=False):
        (self._urgent if urgent else self._background).put((video_id, done))

    @staticmethod
    def _run(jobs):
        ydl = _new_ydl()  # eine Instanz je Thread: YoutubeDL ist nicht threadsicher
        while True:
            video_id, done = jobs.get()
            url = _resolve(ydl, video_id)
            if not url:  # oft hat YouTube die Anmeldung erneuert: mit frisch gelesenen Cookies nochmal
                ydl = _new_ydl()
                url = _resolve(ydl, video_id)
            done(video_id, url)


def _new_ydl():
    ydl = yt_dlp.YoutubeDL(OPTIONS)
    ydl.cookiejar  # Cookies jetzt lesen (~3 s), nicht erst beim ersten Lied
    return ydl


def _resolve(ydl, video_id):
    try:
        info = ydl.extract_info(watch_url(video_id), download=False)
    except Exception as e:  # Netz, YouTube-Änderung, gesperrtes Lied: den Thread nie verlieren
        print("musikecke: could not resolve", video_id, repr(e), flush=True)
        return ""
    wait = (info.get("available_at") or 0) - time.time()
    if wait > MAX_WAIT:  # so lange soll kein Thread blockieren; mpv versucht es dann selbst
        return ""
    time.sleep(max(0.0, wait))  # vor diesem Zeitpunkt liefert YouTube 403
    return info["url"]
