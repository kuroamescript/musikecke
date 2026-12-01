#!/usr/bin/env python3
"""Musikecke: a YouTube Music player that lives on the desktop as a small card."""
import fcntl
import os
import sys
import traceback
from pathlib import Path

os.environ["QT_WAYLAND_SHELL_INTEGRATION"] = "layer-shell"  # must be set before QGuiApplication
os.environ["QT_QUICK_CONTROLS_STYLE"] = "Basic"  # own look for the search field

from PyQt6.QtCore import QObject, QRectF, QUrl, pyqtSlot
from PyQt6.QtGui import QGuiApplication, QRegion
from PyQt6.QtQml import QQmlApplicationEngine

from i18n import Language
from player import Player
from ytm import CACHE, Library

HERE = Path(__file__).resolve().parent


class Shell(QObject):
    """The surface covers the whole screen. Without an input region it would also take clicks on
    empty areas under Wayland, and the desktop below would get none."""

    def __init__(self, engine):
        super().__init__()
        self._engine = engine

    @pyqtSlot(QRectF)
    def setInputArea(self, r):
        windows = self._engine.rootObjects()
        if windows:
            windows[0].setMask(QRegion(r.toAlignedRect()))


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    lock = open(CACHE / "lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        sys.exit("musikecke is already running.")

    # Only log errors in slots; PyQt6 would otherwise abort the whole program
    sys.excepthook = lambda *exc: traceback.print_exception(*exc)
    app = QGuiApplication(sys.argv)
    app.setApplicationName("musikecke")
    app.setOrganizationName("musikecke")
    library = Library()
    player = Player(library)
    app.aboutToQuit.connect(player.shutdown)

    engine = QQmlApplicationEngine()
    ctx = engine.rootContext()
    ctx.setContextProperty("player", player)
    ctx.setContextProperty("library", library)
    language = Language()
    ctx.setContextProperty("language", language)
    shell = Shell(engine)
    ctx.setContextProperty("shell", shell)
    ctx.setContextProperty("screenName", os.environ.get("MUSIKECKE_SCREEN", "DP-1"))
    engine.load(QUrl.fromLocalFile(str(HERE / "musikecke.qml")))
    if not engine.rootObjects():
        sys.exit(1)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
