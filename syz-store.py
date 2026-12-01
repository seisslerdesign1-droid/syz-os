#!/usr/bin/env python3
"""SyZ Store: ein Eintrag pro Programm, ein Knopf."""
import os
import shutil
import subprocess
import sys

from PyQt6.QtCore import QProcess, Qt, QTimer
from PyQt6.QtGui import QIcon, QPixmap
from PyQt6.QtWidgets import (QApplication, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                             QMessageBox, QProgressBar, QPushButton, QScrollArea, QVBoxLayout, QWidget)

ICONS = os.environ.get("SYZ_ICONS", "/usr/share/syz/store-icons")
EXPORTS = "/var/lib/flatpak/exports/share/applications"

# (Kennung, Name, Kategorie, Beschreibung, Suchworte, mitgelieferter Befehl)
APPS = [
    ("com.google.Chrome", "Google Chrome", "Internet", "Der Webbrowser von Google", "browser", "syz-chrome-open"),
    ("org.mozilla.firefox", "Firefox", "Internet", "Der Webbrowser von Mozilla", "browser mozilla", ""),
    ("com.brave.Browser", "Brave", "Internet", "Browser mit Werbeblocker", "browser", ""),
    ("com.microsoft.Edge", "Microsoft Edge", "Internet", "Der Webbrowser von Microsoft", "browser", ""),
    ("com.opera.Opera", "Opera", "Internet", "Webbrowser von Opera", "browser", ""),
    ("thunderbird", "Thunderbird", "Internet", "E-Mail-Programm", "mail email e-mail outlook", "thunderbird"),
    ("com.valvesoftware.Steam", "Steam", "Spiele", "Spiele kaufen und spielen", "games valve", ""),
    ("com.heroicgameslauncher.hgl", "Heroic", "Spiele", "Spiele von Epic, GOG und Amazon", "epic gog", ""),
    ("net.lutris.Lutris", "Lutris", "Spiele", "Windows-Spiele verwalten", "games battle.net", ""),
    ("org.prismlauncher.PrismLauncher", "Prism Launcher", "Spiele", "Starter für Minecraft", "minecraft", ""),
    ("com.discordapp.Discord", "Discord", "Chat", "Chat und Sprachanrufe", "", ""),
    ("org.telegram.desktop", "Telegram", "Chat", "Nachrichten-App", "messenger", ""),
    ("org.signal.Signal", "Signal", "Chat", "Verschlüsselte Nachrichten", "messenger", ""),
    ("us.zoom.Zoom", "Zoom", "Chat", "Videokonferenzen", "meeting video", ""),
    ("com.spotify.Client", "Spotify", "Medien", "Musik und Podcasts", "musik", ""),
    ("vlc", "VLC", "Medien", "Spielt Videos und Musik ab", "video player", "vlc"),
    ("com.obsproject.Studio", "OBS Studio", "Medien", "Aufnehmen und live streamen", "stream aufnahme", ""),
    ("org.kde.kdenlive", "Kdenlive", "Medien", "Videos schneiden", "videoschnitt", ""),
    ("org.audacityteam.Audacity", "Audacity", "Medien", "Ton aufnehmen und schneiden", "audio", ""),
    ("org.libreoffice.LibreOffice", "LibreOffice", "Büro", "Texte, Tabellen, Präsentationen", "office word excel powerpoint", ""),
    ("org.onlyoffice.desktopeditors", "ONLYOFFICE", "Büro", "Büroprogramm für Office-Dateien", "office word excel", ""),
    ("org.gimp.GIMP", "GIMP", "Kreativ", "Bilder bearbeiten", "foto photoshop", ""),
    ("org.inkscape.Inkscape", "Inkscape", "Kreativ", "Vektorgrafiken zeichnen", "zeichnen svg", ""),
    ("org.blender.Blender", "Blender", "Kreativ", "3D-Modelle und Animationen", "3d", ""),
    ("com.visualstudio.code", "Visual Studio Code", "Werkzeuge", "Editor zum Programmieren", "vscode code", ""),
    ("com.anydesk.Anydesk", "AnyDesk", "Werkzeuge", "Fernwartung", "remote", ""),
    ("com.rustdesk.RustDesk", "RustDesk", "Werkzeuge", "Fernwartung", "remote teamviewer", ""),
]
CATEGORIES = ["Alle", "Internet", "Spiele", "Chat", "Medien", "Büro", "Kreativ", "Werkzeuge"]
COLORS = ["#0d9488", "#4f46e5", "#c2410c", "#0369a1", "#7c3aed", "#15803d"]

STYLE = """
QWidget { background: #0d1220; color: #f5f7fb; font-size: 14px; }
QLabel { background: transparent; }
QLineEdit { background: #1a2236; border: 1px solid #2c3854; border-radius: 22px; padding: 11px 20px; font-size: 16px; }
QLineEdit:focus { border-color: #2dd4bf; }
QPushButton { background: #1a2236; border: 0; border-radius: 18px; padding: 9px 18px; font-weight: 600; }
QPushButton:hover { background: #263252; }
QPushButton:disabled { color: #8c96ad; }
QPushButton#primary, QPushButton:checked { background: #2dd4bf; color: #07101c; }
QPushButton#link { background: transparent; color: #8c96ad; padding: 4px; font-weight: 400; }
QFrame#card { background: #151c2e; border-radius: 16px; }
QFrame#card QWidget { background: transparent; }
QFrame#card QPushButton { background: #263252; }
QFrame#card QPushButton#primary { background: #2dd4bf; }
QFrame#card QPushButton#link { background: transparent; }
QFrame#card QProgressBar { background: #263252; }
QProgressBar { background: #263252; border: 0; border-radius: 3px; max-height: 6px; }
QProgressBar::chunk { background: #2dd4bf; border-radius: 3px; }
QScrollArea { border: 0; }
"""


def search(query, category="Alle"):
    """Namenstreffer zuerst; Suchworte nur, wenn kein Name passt."""
    q = query.strip().lower()
    if not q:
        return [a for a in APPS if category in ("Alle", a[2])]
    by_name = [a for a in APPS if q in a[1].lower()]
    return by_name or [a for a in APPS if any(w.startswith(q) for w in a[4].split())]


def installed_flatpaks():
    try:
        out = subprocess.run(["flatpak", "list", "--app", "--columns=application"],
                             capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return set()
    return set(out.split())


def in_ram():
    """Wahr, wenn das Live-System ohne persistente Partition laeuft."""
    try:
        with open("/proc/cmdline") as f:
            words = f.read().split()
    except OSError:
        return False
    return "boot=live" in words and "persistence" not in words


def desktop_dir():
    return os.path.expanduser("~/Desktop")


class Card(QFrame):
    def __init__(self, store, app, index):
        super().__init__()
        self.store, self.app = store, app
        self.setObjectName("card")
        self.setFixedHeight(190)
        box = QVBoxLayout(self)
        box.setContentsMargins(16, 14, 16, 10)
        top = QHBoxLayout()
        icon = QLabel()
        icon.setFixedSize(56, 56)
        pix = QPixmap(os.path.join(ICONS, app[0] + ".png"))
        if pix.isNull() and app[5]:
            pix = QIcon.fromTheme(app[5]).pixmap(56, 56)
        if pix.isNull():
            icon.setText(app[1][0])
            icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
            icon.setStyleSheet("background: %s; border-radius: 14px; font-size: 26px; font-weight: 700;" % COLORS[index % len(COLORS)])
        else:
            icon.setPixmap(pix.scaled(56, 56, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        top.addWidget(icon)
        text = QVBoxLayout()
        name = QLabel(app[1])
        name.setStyleSheet("font-size: 17px; font-weight: 700;")
        desc = QLabel(app[3])
        desc.setWordWrap(True)
        desc.setStyleSheet("color: #aab3c8;")
        text.addWidget(name)
        text.addWidget(desc)
        top.addLayout(text, 1)
        box.addLayout(top)
        box.addStretch(1)
        self.status = QLabel("")
        self.status.setStyleSheet("color: #8c96ad; font-size: 12px;")
        box.addWidget(self.status)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        box.addWidget(self.bar)
        row = QHBoxLayout()
        self.remove = QPushButton("Entfernen")
        self.remove.setObjectName("link")
        self.remove.clicked.connect(lambda: store.uninstall(app))
        row.addWidget(self.remove)
        row.addStretch(1)
        self.button = QPushButton()
        self.button.setMinimumWidth(130)
        self.button.clicked.connect(self.press)
        row.addWidget(self.button)
        box.addLayout(row)
        self.refresh()

    def refresh(self):
        key = self.app[0]
        busy = key == self.store.current
        waiting = key in self.store.queue
        ready = bool(self.app[5]) or key in self.store.installed
        self.bar.setVisible(busy)
        self.bar.setRange(0, 100 if self.store.percent else 0)
        self.bar.setValue(self.store.percent)
        self.status.setText(self.store.message if busy else "")
        self.remove.setVisible(ready and not self.app[5] and not busy)
        self.button.setEnabled(not busy and not waiting)
        self.button.setText("Läuft…" if busy else "Wartet…" if waiting else "Öffnen" if ready else "Installieren")
        self.button.setObjectName("" if busy or waiting or ready else "primary")
        self.button.style().unpolish(self.button)
        self.button.style().polish(self.button)

    def press(self):
        if self.app[5]:
            QProcess.startDetached(self.app[5], [])
        elif self.app[0] in self.store.installed:
            QProcess.startDetached("flatpak", ["run", self.app[0]])
        else:
            self.store.install(self.app)


class Store(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("SyZ Store")
        self.resize(1080, 720)
        self.installed = installed_flatpaks()
        self.queue, self.current, self.action, self.process = [], None, "", None
        self.percent, self.message, self.log = 0, "", ""
        self.category, self.cards, self.columns = "Alle", [], 3
        box = QVBoxLayout(self)
        box.setContentsMargins(24, 20, 24, 16)
        box.setSpacing(14)
        title = QLabel("SyZ Store")
        title.setStyleSheet("font-size: 26px; font-weight: 800;")
        box.addWidget(title)
        self.field = QLineEdit()
        self.field.setPlaceholderText("Programm suchen, zum Beispiel Steam oder Chrome")
        self.field.textChanged.connect(self.show_apps)
        box.addWidget(self.field)
        chips = QHBoxLayout()
        self.chips = []
        for cat in CATEGORIES:
            b = QPushButton(cat)
            b.setCheckable(True)
            b.setChecked(cat == "Alle")
            b.clicked.connect(lambda _, c=cat: self.pick(c))
            chips.addWidget(b)
            self.chips.append((cat, b))
        chips.addStretch(1)
        box.addLayout(chips)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        box.addWidget(self.scroll, 1)
        self.show_apps()

    def pick(self, category):
        self.category = category
        for name, b in self.chips:
            b.setChecked(name == category)
        self.field.clear()
        self.show_apps()

    def show_apps(self):
        found = search(self.field.text(), self.category)
        page = QWidget()
        grid = QGridLayout(page)
        grid.setContentsMargins(0, 0, 8, 0)
        grid.setSpacing(12)
        self.cards = []
        for i, app in enumerate(found):
            card = Card(self, app, APPS.index(app))
            self.cards.append(card)
            grid.addWidget(card, i // self.columns, i % self.columns)
        for c in range(self.columns):
            grid.setColumnStretch(c, 1)
        row = (len(found) + self.columns - 1) // self.columns
        if not found:
            none = QLabel("Dafür gibt es im SyZ Store noch keinen Eintrag.")
            grid.addWidget(none, 0, 0, 1, self.columns)
            more = QPushButton("In allen Programmen suchen")
            more.clicked.connect(lambda: QProcess.startDetached("plasma-discover", ["--search", self.field.text()]))
            grid.addWidget(more, 1, 0, Qt.AlignmentFlag.AlignLeft)
            row = 2
        grid.setRowStretch(row, 1)
        self.scroll.setWidget(page)

    def resizeEvent(self, event):
        columns = max(1, min(4, self.width() // 330))
        if columns != self.columns:
            self.columns = columns
            self.show_apps()
        super().resizeEvent(event)

    def refresh(self):
        for card in self.cards:
            card.refresh()

    def install(self, app):
        free = shutil.disk_usage("/").free / 1e9
        need = 5 if app[2] == "Spiele" else 2
        if free < need:
            hint = ""
            if in_ram():
                hint = ("\n\nNeue Programme liegen gerade nur im Arbeitsspeicher. Ist er voll, "
                        "bleibt der PC hängen. Beschreibe den Stick in Rufus mit persistenter "
                        "Partition oder installiere SyZ OS fest.")
            QMessageBox.warning(
                self, "Zu wenig Speicherplatz",
                "%s braucht etwa %d GB, frei sind nur %.1f GB.%s" % (app[1], need, free, hint))
            return
        self.queue.append(app[0])
        self.next_job()
        self.refresh()

    def uninstall(self, app):
        if self.current:
            QMessageBox.information(self, "Bitte warten", "Es läuft gerade eine Installation.")
            return
        if QMessageBox.question(self, "Entfernen", app[1] + " wirklich entfernen?") != QMessageBox.StandardButton.Yes:
            return
        self.start(app[0], "remove", ["uninstall", "-y", "--system", app[0]])

    def next_job(self):
        if not self.current and self.queue:
            key = self.queue.pop(0)
            self.start(key, "install", ["install", "-y", "--system", "flathub", key])

    def start(self, key, action, args):
        self.current, self.action, self.percent, self.log = key, action, 0, ""
        self.message = "Wird heruntergeladen und installiert…" if action == "install" else "Wird entfernt…"
        self.process = QProcess(self)
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.readyReadStandardOutput.connect(self.read)
        self.process.finished.connect(self.finished)
        self.process.errorOccurred.connect(self.failed_to_start)
        self.process.start("flatpak", args)
        self.refresh()

    def read(self):
        chunk = bytes(self.process.readAllStandardOutput()).decode("utf-8", "replace")
        self.log = (self.log + chunk)[-3000:]
        numbers = [w.rstrip("%") for w in chunk.split() if w.endswith("%") and w.rstrip("%").isdigit()]
        if numbers:
            self.percent = min(100, int(numbers[-1]))
        self.refresh()

    def failed_to_start(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.log = "flatpak wurde nicht gefunden."
            self.finished(1)

    def finished(self, code, *_):
        key, action = self.current, self.action
        name = next(a[1] for a in APPS if a[0] == key)
        self.current = None
        self.installed = installed_flatpaks()
        if code != 0:
            box = QMessageBox(QMessageBox.Icon.Warning, "Hat nicht geklappt",
                              name + ": Der Vorgang ist fehlgeschlagen. Prüfe Internet und freien Speicher.", parent=self)
            box.setDetailedText(self.log)
            box.open()
        else:
            self.shortcut(key, action == "install")
        self.next_job()
        self.refresh()

    def shortcut(self, key, add):
        target = os.path.join(desktop_dir(), key + ".desktop")
        source = os.path.join(EXPORTS, key + ".desktop")
        try:
            if add and os.path.exists(source):
                os.makedirs(desktop_dir(), exist_ok=True)
                shutil.copyfile(source, target)
                os.chmod(target, 0o755)
            elif not add and os.path.exists(target):
                os.remove(target)
        except OSError as error:
            print(error, file=sys.stderr)
        if shutil.which("kbuildsycoca6"):
            QProcess.startDetached("kbuildsycoca6", [])

    def closeEvent(self, event):
        if self.current:
            QMessageBox.information(self, "Bitte warten", "Die Installation läuft noch. Du kannst das Fenster minimieren.")
            event.ignore()


def selftest(folder):
    """Wird beim Bau ausgeführt: Suche prüfen und Bildschirmfotos erzeugen."""
    assert [a[1] for a in search("steam")] == ["Steam"]
    assert [a[1] for a in search("Chrome")] == ["Google Chrome"]
    assert len(search("browser")) == 5
    assert search("gibtsnicht") == []
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    store = Store()
    store.show()

    def shot(name):
        app.processEvents()
        assert store.grab().save(os.path.join(folder, name))

    shot("store-vorschau.png")
    store.field.setText("steam")
    shot("store-suche.png")
    store.field.setText("gibtsnicht")
    app.processEvents()
    store.pick("Spiele")
    store.queue.append("com.valvesoftware.Steam")
    store.refresh()
    store.queue.clear()
    store.current, store.action = "com.valvesoftware.Steam", "install"
    store.refresh()
    store.current = None
    store.shortcut("com.valvesoftware.Steam", False)
    print("Selbsttest bestanden")


def main():
    if len(sys.argv) > 2 and sys.argv[1] == "--selftest":
        selftest(sys.argv[2])
        return 0
    app = QApplication(sys.argv)
    app.setApplicationName("syz-store")
    app.setDesktopFileName("syz-store")
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    store = Store()
    store.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
