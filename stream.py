"""Audio URLs for YouTube Music tracks: yt-dlp in-process, kept warm.

mpv could start yt-dlp itself, but that spawns a new process per track and queries several
YouTube clients (measured 5-19 s). Here long-lived threads each keep one yt-dlp instance and
use only the TV client (measured ~3 s, same Premium quality).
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
    "cookiesfrombrowser": (BROWSER,),  # fresh from the browser, see ytm.BROWSER
    # one client, no webpage and no client config: saves three requests per track
    "extractor_args": {"youtube": {"player_client": ["tv"], "player_skip": ["webpage", "configs"]}},
}
MAX_WAIT = 15  # seconds; without Premium YouTube asks for an ad wait before some tracks


def watch_url(video_id):
    return f"https://music.youtube.com/watch?v={video_id}"


class Resolver:
    """Resolves video IDs in the background and reports done(video_id, url); url == "" means
    it could not be resolved (the caller then falls back to mpv's own yt-dlp).

    Two lanes: urgent jobs (the chosen track) have their own thread and never wait behind
    prefetching. Prefetching takes the newest job first, because older ones (the mouse has
    already moved on) are usually no longer needed.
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
        ydl = _new_ydl()  # one instance per thread: YoutubeDL is not thread-safe
        while True:
            video_id, done = jobs.get()
            url = _resolve(ydl, video_id)
            if not url:  # YouTube has often rotated the login: try again with freshly read cookies
                ydl = _new_ydl()
                url = _resolve(ydl, video_id)
            done(video_id, url)


def _new_ydl():
    ydl = yt_dlp.YoutubeDL(OPTIONS)
    ydl.cookiejar  # read the cookies now (~3 s), not on the first track
    return ydl


def _resolve(ydl, video_id):
    try:
        info = ydl.extract_info(watch_url(video_id), download=False)
    except Exception as e:  # network, YouTube change, blocked track: never lose the thread
        print("musikecke: could not resolve", video_id, repr(e), flush=True)
        return ""
    wait = (info.get("available_at") or 0) - time.time()
    if wait > MAX_WAIT:  # no thread should block that long; mpv then tries on its own
        return ""
    time.sleep(max(0.0, wait))  # YouTube answers 403 before this point in time
    return info["url"]
