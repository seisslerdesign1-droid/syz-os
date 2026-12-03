#!/usr/bin/python3
"""Willkommensfenster von SyZ OS: laeuft einmal nach der Installation.

Schritte (je nach Lage): Willkommen, Internet, Dateien von Windows, Programme von Windows,
E-Mail, Gut zu wissen, Fertig.  Die Daten stammen vom Programm Windows-SyZOS-Transfer.exe,
das auf dem Stick liegt: Ordner "SyZ-Transfer" mit manifest.json und Unterordner "Dateien".
"""
import json
import os
import re
import shutil
import subprocess
import sys

MARK = os.path.expanduser("~/.config/syz-willkommen.done")
TRANSFER = "SyZ-Transfer"
STORE_DIRS = ("/media", "/run/media", "/mnt")
FILE_FS = ("vfat", "exfat", "ntfs", "ntfs3", "fuseblk", "ext4", "ext3", "btrfs", "xfs")

# Windows-Ordner (Name im Transfer) -> Ordner in SyZ OS
TARGETS = {
    "Bilder": ("PICTURES", "Bilder"), "Videos": ("VIDEOS", "Videos"), "Dokumente": ("DOCUMENTS", "Dokumente"),
    "Downloads": ("DOWNLOAD", "Downloads"), "Musik": ("MUSIC", "Musik"), "Desktop": ("DESKTOP", "Desktop"),
}

# Windows-Programm -> (Anzeigename in SyZ OS, Kennung im SyZ-Store oder "" wenn schon dabei, Hinweis)
PROGRAMS = [
    (r"google chrome|^chrome", "Google Chrome", "com.google.Chrome", ""),
    (r"firefox", "Firefox", "org.mozilla.firefox", ""),
    (r"brave", "Brave", "com.brave.Browser", ""),
    (r"^opera", "Opera", "com.opera.Opera", ""),
    (r"steam", "Steam", "com.valvesoftware.Steam", ""),
    (r"epic games", "Epic Games Launcher", "epic", ""),
    (r"discord", "Discord", "com.discordapp.Discord", ""),
    (r"telegram", "Telegram", "org.telegram.desktop", ""),
    (r"^zoom", "Zoom", "us.zoom.Zoom", ""),
    (r"spotify", "Spotify", "com.spotify.Client", ""),
    (r"obs studio", "OBS Studio", "com.obsproject.Studio", ""),
    (r"audacity", "Audacity", "org.audacityteam.Audacity", ""),
    (r"blender", "Blender", "org.blender.Blender", ""),
    (r"photoshop|gimp|paint\.net", "GIMP (ähnlich, nicht gleich)", "org.gimp.GIMP", ""),
    (r"illustrator|inkscape|coreldraw", "Inkscape (ähnlich, nicht gleich)", "org.inkscape.Inkscape", ""),
    (r"premiere|davinci|filmora|camtasia|kdenlive", "Kdenlive (ähnlich, nicht gleich)", "org.kde.kdenlive", ""),
    (r"claude", "Claude", "claude", ""),
    (r"chatgpt", "ChatGPT", "chatgpt", ""),
    (r"microsoft (word|excel|powerpoint|office)|office 365|microsoft 365|libreoffice|openoffice",
     'Textverarbeitung ("Word"), Tabellen ("Excel") und Präsentationen ("PowerPoint")', "", "schon dabei"),
    (r"acrobat|adobe reader|foxit|pdf", "PDF-Viewer", "", "schon dabei"),
    (r"winrar|7-zip|winzip|peazip", "ZIP-Dateien entpacken", "", "schon dabei"),
    (r"outlook|thunderbird|windows mail", "E-Mail (Thunderbird)", "", "schon dabei"),
    (r"vlc|media player|potplayer|kmplayer", "Videos (VLC)", "", "schon dabei"),
]
# Das sind keine Programme, die der Nutzer selbst installiert hat
NOISE = re.compile(
    r"(visual c\+\+|redistributable|\.net|runtime|webview|edge|driver|treiber|nvidia|amd |radeon|intel|realtek|"
    r"update|windows|microsoft (update|store|teams)|java|bonjour|apple|wine|cuda|physx|directx|vulkan|chipset|"
    r"bluetooth|touchpad|synaptics|logi |logitech|razer|corsair|steelseries|onedrive|skype|cortana|xbox|"
    r"hp |dell |lenovo|asus|acer|msi |support|helper|installer|setup)", re.I)


# ---------------------------------------------------------------- Logik ohne Oberflaeche

def xdg_dir(kind, fallback):
    try:
        out = subprocess.run(["xdg-user-dir", kind], capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        out = ""
    return out if out and out != os.path.expanduser("~") else os.path.join(os.path.expanduser("~"), fallback)


def is_live():
    try:
        with open("/proc/cmdline") as f:
            return "boot=live" in f.read()
    except OSError:
        return False


def online():
    try:
        out = subprocess.run(["nmcli", "-t", "-g", "STATE", "general"], capture_output=True, text=True, timeout=10).stdout
        return "connected" in out and "disconnected" not in out
    except (OSError, subprocess.SubprocessError):
        return True


def mount_candidates():
    """Haengt Laufwerke ein, die noch nicht eingehaengt sind (Stick, externe Platte)."""
    try:
        out = subprocess.run(["lsblk", "-J", "-o", "PATH,TYPE,FSTYPE,MOUNTPOINT,RM"], capture_output=True, text=True,
                             timeout=20).stdout
        devices = json.loads(out).get("blockdevices", [])
    except (OSError, subprocess.SubprocessError, ValueError):
        return
    stack = list(devices)
    while stack:
        d = stack.pop()
        stack.extend(d.get("children") or [])
        if d.get("type") == "part" and not d.get("mountpoint") and d.get("fstype") in FILE_FS:
            subprocess.run(["udisksctl", "mount", "-b", d["path"]], capture_output=True, timeout=60)


def find_transfers():
    """Alle Ordner 'SyZ-Transfer' mit manifest.json auf eingehaengten Laufwerken."""
    mount_candidates()
    found = []
    roots = set()
    try:
        with open("/proc/self/mounts") as f:
            for line in f:
                parts = line.split()
                if len(parts) > 1 and parts[1].startswith(STORE_DIRS):
                    roots.add(parts[1].replace("\\040", " "))
    except OSError:
        pass
    for root in sorted(roots):
        path = os.path.join(root, TRANSFER)
        if os.path.isfile(os.path.join(path, "manifest.json")):
            found.append(path)
    return found


def read_manifest(path):
    with open(os.path.join(path, "manifest.json"), encoding="utf-8") as f:
        data = json.load(f)
    folders = []
    for item in data.get("ordner", []):
        name = item.get("name", "")
        rel = item.get("pfad") or os.path.join("Dateien", name)
        full = os.path.join(path, rel)
        if name and os.path.isdir(full):
            folders.append({"name": name, "pfad": full, "groesse": int(item.get("groesse", 0))})
    return folders, [p.get("name", "") for p in data.get("programme", []) if p.get("name")]


def match_programs(names):
    """Ergebnis: Liste (Windows-Name, Anzeige, Kennung, Hinweis); Kennung None = keine Alternative."""
    out, seen = [], set()
    for name in sorted(set(names), key=str.lower):
        hit = None
        for pattern, shown, key, note in PROGRAMS:
            if re.search(pattern, name, re.I):
                hit = (name, shown, key, note)
                break
        if hit:
            if hit[1] in seen:
                continue
            seen.add(hit[1])
            out.append(hit)
        elif not NOISE.search(name):
            out.append((name, "keine Alternative gefunden", None, ""))
    out.sort(key=lambda r: (r[2] is None, r[0].lower()))
    return out


def destination(name):
    kind, fallback = TARGETS.get(name, (None, name))
    return xdg_dir(kind, fallback) if kind else os.path.join(os.path.expanduser("~"), fallback)


def copy_tree(src, dst, progress, cancelled=lambda: False):
    """Kopiert Dateien, die es am Ziel nicht (oder mit anderer Groesse) gibt. progress(bytes) pro Datei."""
    errors = 0
    for root, dirs, files in os.walk(src):
        rel = os.path.relpath(root, src)
        target = dst if rel == "." else os.path.join(dst, rel)
        os.makedirs(target, exist_ok=True)
        for name in files:
            if cancelled():
                return errors
            s, d = os.path.join(root, name), os.path.join(target, name)
            try:
                size = os.path.getsize(s)
                if not (os.path.exists(d) and os.path.getsize(d) == size):
                    shutil.copyfile(s, d)
                progress(size)
            except OSError:
                errors += 1
    return errors


def human(n):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return ("%d %s" % (n, unit)) if unit == "B" else ("%.1f %s" % (n, unit)).replace(".", ",")
        n /= 1024.0


# ---------------------------------------------------------------- Oberflaeche

def gui():
    from PyQt6.QtCore import QObject, Qt, QThread, pyqtSignal
    from PyQt6.QtWidgets import (QApplication, QCheckBox, QHBoxLayout, QLabel, QProgressBar, QPushButton,
                                 QScrollArea, QStackedWidget, QVBoxLayout, QWidget)

    class CopyJob(QObject):
        progress = pyqtSignal(int)
        done = pyqtSignal(int)

        def __init__(self, folders):
            super().__init__()
            self.folders, self.stop = folders, False

        def run(self):
            errors = 0
            for f in self.folders:
                errors += copy_tree(f["pfad"], destination(f["name"]), self.progress.emit, lambda: self.stop)
            self.done.emit(errors)

    class InstallJob(QObject):
        step = pyqtSignal(str)
        done = pyqtSignal()

        def __init__(self, keys):
            super().__init__()
            self.keys = keys

        def run(self):
            for key in self.keys:
                self.step.emit(key)
                if "." in key:
                    subprocess.run(["/usr/local/bin/syz-flatpak", key], capture_output=True)
                else:
                    subprocess.run(["pkexec", "/usr/local/sbin/syz-" + key, "install"], capture_output=True)
            self.done.emit()

    class Wizard(QWidget):
        def __init__(self, transfers, folders, programs):
            super().__init__()
            self.setWindowTitle("Willkommen bei SyZ OS")
            self.resize(760, 560)
            self.folders, self.programs = folders, programs
            self.total = sum(f["groesse"] for f in folders) or 1
            self.copied, self.copy_running, self.copy_errors = 0, False, 0
            self.threads = []
            self.pages = []
            outer = QVBoxLayout(self)
            self.stack = QStackedWidget()
            outer.addWidget(self.stack, 1)
            row = QHBoxLayout()
            self.skip = QPushButton("Überspringen")
            self.skip.clicked.connect(self.go_next)
            self.nxt = QPushButton("Weiter")
            self.nxt.setDefault(True)
            self.nxt.clicked.connect(self.on_next)
            row.addWidget(self.skip)
            row.addStretch(1)
            row.addWidget(self.nxt)
            outer.addLayout(row)
            self.build(transfers)
            self.show_page(0)

        # Seiten ------------------------------------------------------
        def page(self, key, title, text="", skip=False, next_text="Weiter"):
            w = QWidget()
            lay = QVBoxLayout(w)
            head = QLabel(title)
            head.setStyleSheet("font-size: 26px; font-weight: 600;")
            head.setWordWrap(True)
            lay.addWidget(head)
            if text:
                body = QLabel(text)
                body.setWordWrap(True)
                body.setStyleSheet("font-size: 15px;")
                lay.addWidget(body)
            self.stack.addWidget(w)
            self.pages.append({"key": key, "w": w, "lay": lay, "skip": skip, "next": next_text})
            return lay

        def build(self, transfers):
            self.page("hallo", "Willkommen bei SyZ OS",
                      "Schön, dass Sie da sind. In wenigen Schritten richten wir alles ein. "
                      "Was Sie nicht brauchen, können Sie überspringen.", next_text="Los geht's")
            if not online():
                lay = self.page("internet", "Mit dem Internet verbinden",
                                "Für Programme und Updates brauchen wir das Internet. Wählen Sie Ihr WLAN aus.",
                                skip=True)
                b = QPushButton("WLAN auswählen")
                b.clicked.connect(lambda: subprocess.Popen(["kcmshell6", "kcm_networkmanagement"]))
                lay.addWidget(b)
                lay.addStretch(1)
            if self.folders:
                lay = self.page("dateien", "Ihre Dateien von Windows",
                                "Diese Ordner wurden von Windows mitgebracht. Wählen Sie, was übernommen werden soll. "
                                "Das Kopieren läuft im Hintergrund, Sie können gleich weitermachen. "
                                "Lassen Sie den Stick so lange stecken.", skip=True, next_text="Übernehmen")
                self.boxes = []
                for f in self.folders:
                    cb = QCheckBox("%s  (%s)" % (f["name"], human(f["groesse"])))
                    cb.setChecked(True)
                    cb.setStyleSheet("font-size: 15px;")
                    lay.addWidget(cb)
                    self.boxes.append((cb, f))
                lay.addStretch(1)
            if self.programs:
                lay = self.page("programme", "Ihre Programme von Windows",
                                "Links stand es unter Windows, rechts bekommen Sie es in SyZ OS. "
                                "Ein Haken installiert das Programm.", skip=True, next_text="Installieren")
                area = QScrollArea()
                area.setWidgetResizable(True)
                inner = QWidget()
                il = QVBoxLayout(inner)
                self.pboxes = []
                for win, shown, key, note in self.programs:
                    line = QHBoxLayout()
                    if key:
                        cb = QCheckBox("%s  →  %s%s" % (win, shown, "  (" + note + ")" if note else ""))
                        cb.setChecked(not note)
                        cb.setEnabled(not note)
                        line.addWidget(cb)
                        if not note:
                            self.pboxes.append((cb, key))
                    else:
                        lbl = QLabel("%s  →  %s" % (win, shown))
                        lbl.setStyleSheet("color: gray;")
                        line.addWidget(lbl)
                    il.addLayout(line)
                il.addStretch(1)
                area.setWidget(inner)
                lay.addWidget(area, 1)
            lay = self.page("mail", "E-Mail mit einem Klick einrichten",
                            "Geben Sie im nächsten Fenster Ihre E-Mail-Adresse und Ihr Passwort ein. "
                            "Der Rest geht von selbst. Bei Gmail oder Outlook meldet man sich im Fenster des Anbieters an.",
                            skip=True, next_text="E-Mail einrichten")
            lay.addStretch(1)
            self.page("tipps", "Gut zu wissen",
                      "• Einen Virenschutz brauchen Sie nicht.\n"
                      "• Windows-Taste + E: Explorer\n• Windows-Taste + D: Desktop zeigen\n"
                      "• Windows-Taste + L: Sperren\n• Windows-Taste + Umschalt + S: Bildschirmfoto\n"
                      "• Strg + Alt + Entf: Task-Manager\n• Windows-Programme: Doppelklick auf die .exe-Datei")
            lay = self.page("fertig", "Fertig", "Viel Freude mit SyZ OS.", next_text="Schließen")
            self.status = QLabel("")
            self.status.setWordWrap(True)
            self.bar = QProgressBar()
            self.bar.setRange(0, 100)
            self.bar.hide()
            lay.addWidget(self.status)
            lay.addWidget(self.bar)
            lay.addStretch(1)
            self.pages[-1]["w"].setProperty("final", True)

        # Ablauf ------------------------------------------------------
        def show_page(self, i):
            self.index = i
            p = self.pages[i]
            self.stack.setCurrentIndex(i)
            self.skip.setVisible(p["skip"])
            self.nxt.setText(p["next"])
            if p["key"] == "fertig":
                self.refresh_status()

        def go_next(self):
            if self.pages[self.index]["key"] == "fertig":
                self.close()
                return
            self.show_page(min(self.index + 1, len(self.pages) - 1))

        def on_next(self):
            key = self.pages[self.index]["key"]
            if key == "dateien":
                chosen = [f for cb, f in self.boxes if cb.isChecked()]
                if chosen:
                    self.start_copy(chosen)
            elif key == "programme":
                keys = [k for cb, k in self.pboxes if cb.isChecked()]
                if keys:
                    self.start_install(keys)
            elif key == "mail":
                subprocess.Popen(["thunderbird"])
            elif key == "fertig":
                self.close()
                return
            self.go_next()

        def start_copy(self, chosen):
            self.total = sum(f["groesse"] for f in chosen) or 1
            self.copied, self.copy_running = 0, True
            job = CopyJob(chosen)
            thread = QThread()
            job.moveToThread(thread)
            thread.started.connect(job.run)
            job.progress.connect(self.on_progress)
            job.done.connect(self.on_copy_done)
            job.done.connect(thread.quit)
            self.threads.append((thread, job))
            thread.start()

        def on_progress(self, n):
            self.copied += n
            self.refresh_status()

        def on_copy_done(self, errors):
            self.copy_running, self.copy_errors = False, errors
            self.refresh_status()

        def start_install(self, keys):
            self.installing = True
            job = InstallJob(keys)
            thread = QThread()
            job.moveToThread(thread)
            thread.started.connect(job.run)
            job.done.connect(self.on_install_done)
            job.done.connect(thread.quit)
            self.threads.append((thread, job))
            thread.start()
            self.refresh_status()

        def on_install_done(self):
            self.installing = False
            self.refresh_status()

        def refresh_status(self):
            lines = []
            if self.copy_running:
                self.bar.show()
                self.bar.setValue(min(100, int(self.copied * 100 / self.total)))
                lines.append("Ihre Dateien werden kopiert … Bitte lassen Sie den Stick stecken.")
            elif self.copied:
                self.bar.hide()
                lines.append("Ihre Dateien sind übernommen." + (" (%d Dateien ließen sich nicht kopieren.)" % self.copy_errors
                                                               if self.copy_errors else "")
                             + " Sie können den Stick jetzt abziehen.")
            if getattr(self, "installing", False):
                lines.append("Ihre Programme werden im Hintergrund installiert.")
            self.status.setText("\n".join(lines))

        def closeEvent(self, event):
            if self.copy_running:
                from PyQt6.QtWidgets import QMessageBox
                if QMessageBox.question(self, "Noch nicht fertig",
                                        "Ihre Dateien werden noch kopiert. Wirklich schließen?") != QMessageBox.StandardButton.Yes:
                    event.ignore()
                    return
            try:
                os.makedirs(os.path.dirname(MARK), exist_ok=True)
                open(MARK, "w").close()
            except OSError:
                pass
            event.accept()

    return QApplication, Wizard


def main():
    if os.path.exists(MARK) or is_live():
        return 0
    transfers = find_transfers()
    folders, names = [], []
    for t in transfers:
        try:
            f, n = read_manifest(t)
        except (OSError, ValueError):
            continue
        folders += f
        names += n
    QApplication, Wizard = gui()
    app = QApplication(sys.argv)
    win = Wizard(transfers, folders, match_programs(names))
    win.show()
    return app.exec()


def selftest():
    import tempfile
    names = ["Google Chrome", "Microsoft Word", "Adobe Photoshop 2024", "Mein Spezialprogramm", "Microsoft Visual C++ 2015 Redistributable",
             "NVIDIA Treiber", "VLC media player", "Discord"]
    res = match_programs(names)
    shown = {r[0]: r[1:] for r in res}
    assert shown["Google Chrome"][1] == "com.google.Chrome"
    assert shown["Microsoft Word"][2] == "schon dabei"
    assert shown["Adobe Photoshop 2024"][1] == "org.gimp.GIMP"
    assert shown["Mein Spezialprogramm"][1] is None
    assert "NVIDIA Treiber" not in shown and "Microsoft Visual C++ 2015 Redistributable" not in shown
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(os.path.join(d, "t/Dateien/Bilder/sub"))
        open(os.path.join(d, "t/Dateien/Bilder/sub/a.jpg"), "wb").write(b"x" * 100)
        json.dump({"version": 1, "ordner": [{"name": "Bilder", "groesse": 100}], "programme": [{"name": "Discord"}]},
                  open(os.path.join(d, "t/manifest.json"), "w"))
        folders, progs = read_manifest(os.path.join(d, "t"))
        assert folders[0]["name"] == "Bilder" and progs == ["Discord"]
        got = []
        errors = copy_tree(folders[0]["pfad"], os.path.join(d, "ziel"), got.append)
        assert errors == 0 and sum(got) == 100 and os.path.exists(os.path.join(d, "ziel/sub/a.jpg"))
    assert human(1536) == "1,5 KB"
    try:
        QApplication, Wizard = gui()
    except ImportError:
        print("WILLKOMMEN-LOGIK-OK (ohne Oberflaeche)")
        return 0
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication([])
    win = Wizard([], [{"name": "Bilder", "pfad": "/tmp", "groesse": 1000}], res)
    keys = [p["key"] for p in win.pages]
    assert keys[0] == "hallo" and keys[-1] == "fertig" and "dateien" in keys and "programme" in keys and "mail" in keys, keys
    win.show_page(len(keys) - 1)
    print("WILLKOMMEN-OK", keys)
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--selftest":
        sys.exit(selftest())
    sys.exit(main())
