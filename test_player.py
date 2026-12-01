"""Player-Tests.

LogicTest läuft ohne Netz: ein Test-Auflöser antwortet auf Befehl, gespielt wird eine stille WAV-Datei.
LiveTest fragt YouTube wirklich ab und misst Ladezeiten; nur mit MUSIKECKE_LIVE=1 (schont das Konto).
"""
import os
import tempfile
import threading
import time
import unittest
import wave
from pathlib import Path

from PyQt6.QtCore import QCoreApplication, QTimer

from player import Player


def track(video_id):
    return {"kind": "track", "videoId": video_id, "artist": "Test, Künstler", "title": video_id,
            "album": "", "cover": "", "length": 0.0}


def wait_for(cond, timeout):
    end = time.time() + timeout
    while not cond() and time.time() < end:
        QCoreApplication.processEvents()
        time.sleep(0.02)
    return cond()


def close(p):
    for t in p.findChildren(QTimer):  # sonst fragt der Timer das beendete mpv ab
        t.stop()
    p._resolved.disconnect()  # späte Ergebnisse der Auflöse-Threads nicht mehr ans beendete mpv geben
    QCoreApplication.removePostedEvents(p)
    p.shutdown()


class FakeResolver:
    """Merkt sich Aufträge; der Test entscheidet, wann und womit sie fertig werden."""

    def __init__(self):
        self.jobs = []

    def submit(self, video_id, done, urgent=False):
        self.jobs.append((video_id, done, urgent))

    def finish(self, video_id, url):
        for job in [j for j in self.jobs if j[0] == video_id]:
            self.jobs.remove(job)
            job[1](video_id, url)


class FakeLibrary:
    def __init__(self):
        self.release = threading.Event()

    def radio_after(self, video_id):
        self.release.wait(5)
        return [track("radio1"), track("radio2")]


class LogicTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QCoreApplication.instance() or QCoreApplication([])
        cls.tmp = tempfile.TemporaryDirectory()
        cls.wav = str(Path(cls.tmp.name) / "still.wav")
        with wave.open(cls.wav, "wb") as w:  # 3 s Stille
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(8000)
            w.writeframes(b"\0\0" * 8000 * 3)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.fake, self.lib = FakeResolver(), FakeLibrary()
        self.p = Player(self.lib, resolver=self.fake)
        self.p._mpv.mute = True
        self.p._mpv["ytdl"] = False  # Rückfall nie ins Netz

    def tearDown(self):
        self.lib.release.set()
        close(self.p)

    def files(self):
        return [e["filename"] for e in self.p._mpv.playlist]

    def test_click_is_urgent_and_shows_new_track_at_once(self):
        p = self.p
        p.play([track("a"), track("b"), track("c")], 1, False)
        self.assertEqual((p.title, p.loading), ("b", True))
        self.assertIn(("b", True), [(v, u) for v, _, u in self.fake.jobs], "Klick muss eilig aufgelöst werden")

    def test_queue_and_playlist_stay_aligned(self):
        p = self.p
        p.play([track("a"), track("b"), track("c")], 1, False)
        self.fake.finish("b", self.wav)
        self.assertTrue(wait_for(lambda: p._mpv.playlist_pos == 1 and not p.loading, 3), "gewähltes Lied startet nicht")
        self.fake.finish("a", self.wav + "?a")  # Nachbarn wurden vorgeladen
        self.fake.finish("c", self.wav + "?c")
        self.assertEqual(self.files(), [self.wav + "?a", self.wav, self.wav + "?c"])
        self.assertEqual(p._mpv.playlist_pos, 1, "laufendes Lied darf nicht verschoben werden")

    def test_failed_resolve_does_not_hang_loading(self):
        p = self.p
        p.play([track("a")], 0, False)
        self.fake.finish("a", "")  # nicht auflösbar
        self.assertIsNone(p._pending)
        self.assertTrue(wait_for(lambda: not p.loading, 3), "Anzeige hängt auf Lädt")

    def test_pause_cancels_loading(self):
        p = self.p
        p.play([track("a")], 0, False)
        p.playPause()
        self.assertFalse(p.loading)
        self.fake.finish("a", self.wav)  # kommt zu spät: darf nicht mehr starten
        self.assertFalse(wait_for(lambda: (p._mpv.time_pos or 0) > 0, 1))

    def test_radio_of_old_list_is_dropped(self):
        p = self.p
        p.play([track("a")], 0, True)  # Radio lädt nach, sobald das Lied läuft
        self.fake.finish("a", self.wav)
        self.assertTrue(wait_for(lambda: p._fetching, 2))
        p.play([track("b"), track("c")], 0, False)  # andere Liste, bevor das Radio ankommt
        self.lib.release.set()
        wait_for(lambda: False, 0.5)
        self.assertEqual([t["videoId"] for t in p._queue], ["b", "c"])
        self.assertEqual(len(self.files()), 2)

    def test_new_list_at_same_position_counts_as_new_track(self):
        p = self.p
        seen = []
        p.changed.connect(lambda: seen.append(p.title))  # was die Oberfläche bei jeder Meldung sieht
        p.play([track("a")], 0, False)
        p.play([track("b")], 0, False)
        self.assertIn("b", seen, "Oberfläche nicht über neues Lied informiert")

    def test_unplayable_track_reports_error(self):
        p = self.p
        p._mpv.loadfile("/gibt/es/nicht.opus")
        self.assertTrue(wait_for(lambda: p.error, 3), "kein Fehlerzustand")
        p.play([track("a")], 0, False)  # neue Auswahl räumt die Meldung weg
        self.assertEqual(p.error, "")


@unittest.skipUnless(os.environ.get("MUSIKECKE_LIVE") == "1", "Live-Test nur mit MUSIKECKE_LIVE=1")
class LiveTest(unittest.TestCase):
    TRACKS = [track("dQw4w9WgXcQ"), track("9bZkp7q19f0")]

    def setUp(self):
        self.app = QCoreApplication.instance() or QCoreApplication([])
        self.p = Player(None)
        self.p._mpv.mute = True

    def tearDown(self):
        close(self.p)

    def audible(self, index):
        return lambda: self.p._mpv.playlist_pos == index and (self.p._mpv.time_pos or 0) > 0.05

    def test_click_plays_and_next_is_instant(self):
        p = self.p
        start = time.time()
        p.play(self.TRACKS, 0, False)
        self.assertTrue(wait_for(self.audible(0), 15), "geklicktes Lied spielt nicht")
        print(f"\n  Klick bis Ton: {time.time() - start:.1f} s")
        self.assertTrue(wait_for(lambda: "googlevideo" in p._mpv.playlist[1]["filename"], 15), "nicht vorgeladen")
        start = time.time()
        p.next()
        self.assertTrue(wait_for(self.audible(1), 5))
        print(f"  Weiter bis Ton: {time.time() - start:.1f} s")
        self.assertLess(time.time() - start, 2.0)
        self.assertEqual(p._mpv.media_title, "Test, Künstler – 9bZkp7q19f0")

    def test_warmed_track_starts_fast(self):
        p = self.p
        p.warm(self.TRACKS[1]["videoId"])  # so wie beim Zeigen mit der Maus in der Bibliothek
        self.assertTrue(wait_for(lambda: p._fresh(self.TRACKS[1]["videoId"]), 15), "nicht vorgewärmt")
        start = time.time()
        p.play(self.TRACKS, 1, False)
        self.assertTrue(wait_for(self.audible(1), 5))
        print(f"\n  Klick nach Vorwärmen bis Ton: {time.time() - start:.1f} s")
        self.assertLess(time.time() - start, 2.0)


if __name__ == "__main__":
    unittest.main()
