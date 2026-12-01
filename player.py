"""The player: YouTube Music tracks through libmpv (audio only).

The queue (`_queue`) and the mpv playlist are aligned: entry i belongs to track i. Every entry
starts as a YouTube page (mpv can open it with yt-dlp itself as a fallback) and is swapped for
the direct audio URL as soon as `stream.Resolver` has delivered it.
mpv-mpris registers the player with the system (media keys, headset, lock screen, Plasma widget).

All state changes happen in the Qt main thread; background threads only report via signals.
"""
import ctypes
import ctypes.util
import locale
import threading
import time
from pathlib import Path

# load libmpv globally, otherwise the mpv-mpris plugin cannot find the mpv functions
ctypes.CDLL(ctypes.util.find_library("mpv"), mode=ctypes.RTLD_GLOBAL)
import mpv  # noqa: E402
from PyQt6.QtCore import QObject, QTimer, pyqtProperty, pyqtSignal, pyqtSlot  # noqa: E402

from i18n import TEXT  # noqa: E402
from stream import Resolver, watch_url  # noqa: E402
from ytm import BROWSER  # noqa: E402

MPRIS_PLUGIN = Path("/usr/lib/mpv-mpris/mpris.so")
URL_TTL = 5 * 3600  # YouTube URLs expire after ~6 h; fetch new ones with some margin


class Player(QObject):
    changed = pyqtSignal()
    positionChanged = pyqtSignal()
    volumeChanged = pyqtSignal()
    _more = pyqtSignal(int, list)       # queue generation, more radio tracks
    _resolved = pyqtSignal(str, str)    # videoId, audio URL ("" = could not be resolved)
    _failed = pyqtSignal()

    def __init__(self, library, resolver=None):
        super().__init__()
        self._lib = library
        # fallback when our own resolving fails: mpv opens the YouTube page itself
        opts = {"video": False, "ytdl": True, "ytdl_format": "bestaudio/best", "ytdl_raw_options": f"cookies-from-browser={BROWSER}",
                # buffer sized for audio, not video (default 150 + 50 MiB): a whole track (~20 MiB) still fits
                "demuxer_max_bytes": "32MiB", "demuxer_max_back_bytes": "16MiB"}
        if MPRIS_PLUGIN.exists():
            opts["scripts"] = str(MPRIS_PLUGIN)
        locale.setlocale(locale.LC_NUMERIC, "C")  # libmpv refuses to start otherwise (Qt sets the system locale)
        self._mpv = mpv.MPV(**opts)

        self._queue, self._index, self._radio = [], -1, False
        self._generation, self._fetching = 0, False  # generation: drops radio results of old lists
        self._playing, self._loading, self._pos, self._volume, self._error = False, False, 0.0, None, ""
        self._pending = None            # videoId of the chosen track whose URL is still being fetched
        self._urls = {}                 # videoId → (URL, time)
        self._resolving = set()         # videoIds currently being resolved
        self._resolver = resolver or Resolver()

        self._more.connect(self._append)
        self._resolved.connect(self._on_resolved)
        self._failed.connect(self._on_failed)

        @self._mpv.event_callback("end-file")
        def _ended(event):  # runs in the mpv thread: only send the signal
            if event.data.reason == mpv.MpvEventEndFile.ERROR:
                self._failed.emit()
        QTimer(self, interval=200, timeout=self._poll).start()

    def shutdown(self):
        self._mpv.terminate()

    # ---------- state for QML ----------
    def _cur(self, key, default=""):
        return self._queue[self._index][key] if 0 <= self._index < len(self._queue) else default

    available = pyqtProperty(bool, lambda s: 0 <= s._index < len(s._queue), notify=changed)
    playing = pyqtProperty(bool, lambda s: s._playing or s._pending is not None, notify=changed)
    loading = pyqtProperty(bool, lambda s: s._loading or s._pending is not None, notify=changed)  # chosen, no sound yet
    error = pyqtProperty(str, lambda s: s._error, notify=changed)  # "" = all good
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
        """Take over mpv's state, including changes from outside (track end, media keys, volume)."""
        m = self._mpv
        if m.volume != self._volume:
            self._volume = m.volume
            self.volumeChanged.emit()
        if self._pending is not None:  # chosen track is still loading: the display stays on the new title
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
        if self._error and time_pos:  # the next track is playing: the error message is resolved
            self._error = ""
            self.changed.emit()
        pos = time_pos or 0.0
        if pos != self._pos:
            self._pos = pos
            self.positionChanged.emit()

    def _on_failed(self):
        # no title in the message: mpv moves on at once, so the index already points to the next track
        self._error = TEXT["unplayable"]
        self.changed.emit()

    # ---------- switching tracks: one path for click, next, previous ----------
    def _jump(self, i):
        """Start track i. If its URL is not known yet, the old track goes quiet and the display
        shows the new one as loading until `_on_resolved` starts it."""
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
            self._resolving.add(vid)  # urgent even if it is already being prefetched: that may take a while
            self._resolver.submit(vid, self._resolved.emit, urgent=True)
        self.changed.emit()

    def _start(self, i):
        hit = self._urls.get(self._queue[i]["videoId"])
        if hit and self._queue[i].get("url") != hit[0]:  # e.g. the same track with an expired URL
            self._swap(i, hit)
        self._mpv.playlist_pos = i
        self._mpv.pause = False
        self._after_track_change()

    def _after_track_change(self):
        self._prefetch()
        self._maybe_more()

    # ---------- URLs ----------
    def _fresh(self, vid):
        hit = self._urls.get(vid)
        return hit is not None and time.time() - hit[1] < URL_TTL

    def _prefetch(self):
        """Resolve the neighbours ahead of time so next and previous are instant."""
        for i in (self._index + 1, self._index - 1):
            if 0 <= i < len(self._queue):
                self.warm(self._queue[i]["videoId"])

    @pyqtSlot(str)
    def warm(self, video_id):
        """Fetch the URL in the background, e.g. when the mouse rests on a track in the library."""
        if not self._fresh(video_id) and video_id not in self._resolving:
            self._resolving.add(video_id)
            self._resolver.submit(video_id, self._resolved.emit)

    def _on_resolved(self, vid, url):
        self._resolving.discard(vid)
        if url and not self._fresh(vid):  # if resolved twice (urgent + prefetch), the first one wins
            now = time.time()
            self._urls = {k: v for k, v in self._urls.items() if now - v[1] < URL_TTL}
            self._urls[vid] = (url, now)
            self._apply_urls()
        if vid == self._pending:  # without a URL the entry stays a YouTube page: mpv resolves it itself
            self._pending = None
            self._start(self._index)
            self.changed.emit()

    def _apply_urls(self):
        """Put known URLs into the mpv playlist, in one pass and only where needed.
        The playing track is never swapped (mpv would restart it)."""
        current = self._mpv.playlist_pos
        for i, t in enumerate(self._queue):
            hit = self._urls.get(t["videoId"])
            if hit and i != current and t.get("url") != hit[0]:
                self._swap(i, hit)

    def _swap(self, i, hit):
        t = self._queue[i]
        self._mpv.loadfile(hit[0], "insert-at", i, force_media_title=_title(t))
        self._mpv.playlist_remove(i + 1)  # insert + remove: the playlist stays aligned
        t["url"], t["url_at"] = hit

    def _current_expired(self):
        t = self._queue[self._index] if 0 <= self._index < len(self._queue) else {}
        return "url_at" in t and time.time() - t["url_at"] > URL_TTL

    # ---------- queue ----------
    def _load(self, tracks):
        for t in tracks:  # "append" only queues; starting goes through _jump/_start
            self._mpv.loadfile(watch_url(t["videoId"]), "append", force_media_title=_title(t))

    @pyqtSlot(list, int, bool)
    def play(self, items, index, radio):
        """Play items[index], then the remaining tracks of the list.
        radio=True: only this track, followed by a matching radio."""
        if not 0 <= index < len(items) or items[index].get("kind") != "track":
            return
        chosen = dict(items[index])
        if radio:
            tracks, index = [chosen], 0
        else:
            index = sum(1 for t in items[:index] if t.get("kind") == "track")  # index after filtering
            tracks = [dict(t) for t in items if t.get("kind") == "track"]
        print(f"musikecke: playing {len(tracks)} track(s) from #{index + 1}, radio={radio}", flush=True)
        self._queue, self._radio = tracks, radio
        self._generation += 1
        self._fetching = False
        self._mpv.stop()
        self._load(tracks)
        self._apply_urls()  # put already resolved tracks in directly
        self._jump(index)

    def _maybe_more(self):
        """Near the end of a radio queue: fetch more tracks."""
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
        if generation != self._generation:  # another list was chosen meanwhile: this radio doesn't belong to it
            return
        self._fetching = False
        self._queue += tracks
        self._load(tracks)
        self._apply_urls()
        self._prefetch()

    # ---------- buttons ----------
    def _seek(self, seconds):
        try:
            self._mpv.seek(seconds, "absolute")
        except SystemError:  # track still loading and not seekable: ignore the click
            pass

    @pyqtSlot()
    def previous(self):
        if self._pending is None and ((self._mpv.time_pos or 0) > 3 or self._index <= 0):
            self._seek(0)
        elif self._index > 0:
            self._jump(self._index - 1)

    @pyqtSlot()
    def playPause(self):
        if self._pending is not None:  # still loading: pause cancels the loading
            self._pending = None
            self.changed.emit()
        elif self._mpv.pause and self._current_expired():  # after a long pause: fetch a new URL
            self._jump(self._index)  # shortcut: restarts the track from the beginning; remember the position if that bothers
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
    """Title for mpv-mpris (otherwise it would only show the URL); %bytes% form because python-mpv
    separates options with commas and artist lists contain commas."""
    name = f"{t['artist']} – {t['title']}"
    return f"%{len(name.encode())}%{name}"
