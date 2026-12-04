#!/usr/bin/python3
"""Bildschirmfoto in SyZ OS: Auswahl (Bereich, Vollbild, aktives Fenster, Fenster waehlen), danach nur zwei Knoepfe:
Speichern unter / Kopieren. Aufgenommen wird mit Spectacle im Hintergrund."""
import datetime
import os
import subprocess
import sys
import tempfile

MODI = [
    ("Rechteckiger Bereich", ["-r"]),
    ("Vollbild", ["-f"]),
    ("Aktives Fenster", ["-a"]),
    ("Fenster auswählen (3 Sekunden Zeit)", ["-u", "-d", "3000"]),
]


def befehl(flags, datei):
    return ["spectacle", "-b", "-n"] + flags + ["-o", datei]


def vorschlag(ordner):
    name = "Bildschirmfoto_%s.png" % datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    return os.path.join(ordner, name)


def gui():
    from PyQt6.QtCore import Qt, QTimer
    from PyQt6.QtGui import QGuiApplication, QImage
    from PyQt6.QtWidgets import (QApplication, QFileDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget)

    app = QApplication(sys.argv)
    app.setApplicationName("syz-screenshot")
    datei = os.path.join(tempfile.gettempdir(), "syz-bildschirmfoto-%d.png" % os.getpid())

    def mitte(w):
        geo = QGuiApplication.primaryScreen().availableGeometry()
        w.adjustSize()
        w.move(geo.center() - w.rect().center())

    class Wahl(QWidget):
        def __init__(self):
            super().__init__()
            self.setWindowTitle("Bildschirmfoto")
            lay = QVBoxLayout(self)
            kopf = QLabel("Was soll aufgenommen werden?")
            kopf.setStyleSheet("font-size: 16px; font-weight: 600;")
            lay.addWidget(kopf)
            for text, flags in MODI:
                b = QPushButton(text)
                b.setStyleSheet("font-size: 15px; padding: 10px;")
                b.clicked.connect(lambda _=False, f=flags: self.start(f))
                lay.addWidget(b)

        def start(self, flags):
            self.hide()
            QTimer.singleShot(400, lambda: self.aufnehmen(flags))

        def aufnehmen(self, flags):
            subprocess.run(befehl(flags, datei))
            if not os.path.exists(datei) or os.path.getsize(datei) == 0:
                app.quit()
                return
            self.dialog = Ende()
            self.dialog.show()
            mitte(self.dialog)

        def keyPressEvent(self, e):
            if e.key() == Qt.Key.Key_Escape:
                app.quit()

    class Ende(QWidget):
        def __init__(self):
            super().__init__()
            self.setWindowTitle("Bildschirmfoto")
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
            lay = QHBoxLayout(self)
            for text, fn in (("Speichern unter", self.speichern), ("Kopieren", self.kopieren)):
                b = QPushButton(text)
                b.setStyleSheet("font-size: 17px; padding: 14px 22px;")
                b.clicked.connect(fn)
                lay.addWidget(b)

        def kopieren(self):
            QGuiApplication.clipboard().setImage(QImage(datei))
            QTimer.singleShot(800, app.quit)

        def speichern(self):
            ordner = os.path.join(os.path.expanduser("~"), "Bilder")
            if not os.path.isdir(ordner):
                ordner = os.path.expanduser("~")
            ziel, _ = QFileDialog.getSaveFileName(self, "Speichern unter", vorschlag(ordner), "Bild (*.png)")
            if ziel:
                if not ziel.lower().endswith(".png"):
                    ziel += ".png"
                QImage(datei).save(ziel)
                app.quit()

        def keyPressEvent(self, e):
            if e.key() == Qt.Key.Key_Escape:
                app.quit()

    app.aboutToQuit.connect(lambda: os.path.exists(datei) and os.remove(datei))
    w = Wahl()
    if "--bereich" in sys.argv:
        QTimer.singleShot(0, lambda: w.start(["-r"]))
    else:
        w.show()
        mitte(w)
    return app.exec()


def selftest():
    assert befehl(["-r"], "/tmp/x.png")[:3] == ["spectacle", "-b", "-n"] and befehl(["-r"], "/tmp/x.png")[-2:] == ["-o", "/tmp/x.png"]
    assert len(MODI) == 4
    assert vorschlag("/home/x/Bilder").startswith("/home/x/Bilder/Bildschirmfoto_") and vorschlag("/a").endswith(".png")
    try:
        import PyQt6  # noqa: F401
    except ImportError:
        print("SCREENSHOT-OK (ohne Oberflaeche)")
        return 0
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    print("SCREENSHOT-OK")
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--selftest":
        sys.exit(selftest())
    sys.exit(gui())
