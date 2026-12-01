"""Player tests.

LogicTest runs offline: a fake resolver answers on command and a silent WAV file is played.
LiveTest really queries YouTube and measures load times; only with MUSIKECKE_LIVE=1 (spares the account).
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
    return {"kind": "track", "videoId": video_id, "artist": "Test, Artist", "title": video_id,
            "album": "", "cover": "", "length": 0.0}


def wait_for(cond, timeout):
    end = time.time() + timeout
    while not cond() and time.time() < end:
        QCoreApplication.processEvents()
        time.sleep(0.02)
    return cond()


def close(p):
    for t in p.findChildren(QTimer):  # otherwise the timer would poll the terminated mpv
        t.stop()
    p._resolved.disconnect()  # don't hand late resolver results to the terminated mpv
    QCoreApplication.removePostedEvents(p)
    p.shutdown()


class FakeResolver:
    """Records jobs; the test decides when and with what they finish."""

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
        with wave.open(cls.wav, "wb") as w:  # 3 s of silence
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
        self.p._mpv["ytdl"] = False  # the fallback never goes to the network

    def tearDown(self):
        self.lib.release.set()
        close(self.p)

    def files(self):
        return [e["filename"] for e in self.p._mpv.playlist]

    def test_click_is_urgent_and_shows_new_track_at_once(self):
        p = self.p
        p.play([track("a"), track("b"), track("c")], 1, False)
        self.assertEqual((p.title, p.loading), ("b", True))
        self.assertIn(("b", True), [(v, u) for v, _, u in self.fake.jobs], "a click must be resolved urgently")

    def test_queue_and_playlist_stay_aligned(self):
        p = self.p
        p.play([track("a"), track("b"), track("c")], 1, False)
        self.fake.finish("b", self.wav)
        self.assertTrue(wait_for(lambda: p._mpv.playlist_pos == 1 and not p.loading, 3), "chosen track does not start")
        self.fake.finish("a", self.wav + "?a")  # the neighbours were prefetched
        self.fake.finish("c", self.wav + "?c")
        self.assertEqual(self.files(), [self.wav + "?a", self.wav, self.wav + "?c"])
        self.assertEqual(p._mpv.playlist_pos, 1, "the playing track must not move")

    def test_failed_resolve_does_not_hang_loading(self):
        p = self.p
        p.play([track("a")], 0, False)
        self.fake.finish("a", "")  # cannot be resolved
        self.assertIsNone(p._pending)
        self.assertTrue(wait_for(lambda: not p.loading, 3), "display stuck on loading")

    def test_pause_cancels_loading(self):
        p = self.p
        p.play([track("a")], 0, False)
        p.playPause()
        self.assertFalse(p.loading)
        self.fake.finish("a", self.wav)  # arrives too late: must not start any more
        self.assertFalse(wait_for(lambda: (p._mpv.time_pos or 0) > 0, 1))

    def test_radio_of_old_list_is_dropped(self):
        p = self.p
        p.play([track("a")], 0, True)  # the radio fetches more once the track plays
        self.fake.finish("a", self.wav)
        self.assertTrue(wait_for(lambda: p._fetching, 2))
        p.play([track("b"), track("c")], 0, False)  # another list before the radio arrives
        self.lib.release.set()
        wait_for(lambda: False, 0.5)
        self.assertEqual([t["videoId"] for t in p._queue], ["b", "c"])
        self.assertEqual(len(self.files()), 2)

    def test_new_list_at_same_position_counts_as_new_track(self):
        p = self.p
        seen = []
        p.changed.connect(lambda: seen.append(p.title))  # what the UI sees on every notification
        p.play([track("a")], 0, False)
        p.play([track("b")], 0, False)
        self.assertIn("b", seen, "UI not told about the new track")

    def test_unplayable_track_reports_error(self):
        p = self.p
        p._mpv.loadfile("/does/not/exist.opus")
        self.assertTrue(wait_for(lambda: p.error, 3), "no error state")
        p.play([track("a")], 0, False)  # a new choice clears the message
        self.assertEqual(p.error, "")


@unittest.skipUnless(os.environ.get("MUSIKECKE_LIVE") == "1", "live test only with MUSIKECKE_LIVE=1")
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
        self.assertTrue(wait_for(self.audible(0), 15), "clicked track does not play")
        print(f"\n  click to sound: {time.time() - start:.1f} s")
        self.assertTrue(wait_for(lambda: "googlevideo" in p._mpv.playlist[1]["filename"], 15), "not prefetched")
        start = time.time()
        p.next()
        self.assertTrue(wait_for(self.audible(1), 5))
        print(f"  next to sound: {time.time() - start:.1f} s")
        self.assertLess(time.time() - start, 2.0)
        self.assertEqual(p._mpv.media_title, "Test, Artist – 9bZkp7q19f0")

    def test_warmed_track_starts_fast(self):
        p = self.p
        p.warm(self.TRACKS[1]["videoId"])  # like resting the mouse on a track in the library
        self.assertTrue(wait_for(lambda: p._fresh(self.TRACKS[1]["videoId"]), 15), "not warmed")
        start = time.time()
        p.play(self.TRACKS, 1, False)
        self.assertTrue(wait_for(self.audible(1), 5))
        print(f"\n  click after warming to sound: {time.time() - start:.1f} s")
        self.assertLess(time.time() - start, 2.0)


if __name__ == "__main__":
    unittest.main()
