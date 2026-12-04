#!/usr/bin/env python3
"""SyZ Arbeitsplatz: zeigt alle Laufwerke wie in Windows (mit Groesse und Belegung).
Doppelklick oeffnet das Laufwerk. Mit --wache: oeffnet neu eingesteckte USB-Sticks von selbst."""
import json
import os
import shutil
import subprocess
import sys
import time

EFI_UND_CO = {"c12a7328-f81f-11d2-ba4b-00a0c93ec93b", "e3c9e316-0b5c-4db8-817d-f92df00215ae",
              "de94bba4-06d1-4d40-a16a-bfd50179d6ac", "21686148-6449-6e6f-744e-656564454649"}


def groesse(b):
    for einheit, f in (("TB", 1e12), ("GB", 1e9), ("MB", 1e6)):
        if b >= f:
            return ("%.1f %s" % (b / f, einheit)).replace(".", ",")
    return "%d KB" % (b // 1000)


def lsblk():
    try:
        out = subprocess.run(["lsblk", "-J", "-b", "-o", "NAME,PATH,TYPE,SIZE,FSTYPE,LABEL,MOUNTPOINT,RM,HOTPLUG,TRAN,PARTTYPE,MODEL,PKNAME"],
                             capture_output=True, text=True, timeout=10).stdout
        return json.loads(out)
    except (OSError, ValueError, subprocess.SubprocessError):
        return {"blockdevices": []}


def laufwerke(daten=None):
    """Liste von Laufwerken: dict(pfad, name, groesse, mount, extern, fs)."""
    daten = daten if daten is not None else lsblk()
    ergebnis = []

    def durch(dev, eltern=None):
        typ = dev.get("type")
        fs = dev.get("fstype")
        if typ in ("part", "disk") and fs and fs not in ("swap", "LVM2_member", "crypto_LUKS", "linux_raid_member", "squashfs") \
                and (dev.get("parttype") or "").lower() not in EFI_UND_CO and not str(dev.get("name", "")).startswith(("loop", "zram", "ram")):
            wurzel = eltern or dev
            extern = bool(int(wurzel.get("hotplug") or 0)) or bool(int(wurzel.get("rm") or 0)) or wurzel.get("tran") == "usb"
            mount = dev.get("mountpoint")
            if mount in ("[SWAP]",):
                return
            name = dev.get("label") or ""
            if mount in ("/", "/run/live/medium", "/run/live/medium/") or (mount or "").startswith("/run/live"):
                if mount == "/":
                    name = name or "SyZ OS"
                else:
                    name = "SyZ OS Stick"
            if not name:
                name = "USB-Stick" if extern else "Festplatte"
            ergebnis.append({"platte": wurzel["path"], "pfad": dev["path"], "name": name, "groesse": int(dev.get("size") or 0), "mount": mount,
                             "extern": extern, "fs": fs})
        for kind in dev.get("children") or []:
            durch(kind, dev if typ == "disk" else eltern)

    for d in daten.get("blockdevices", []):
        durch(d)
    return ergebnis


def belegung(mount):
    if not mount:
        return None
    try:
        u = shutil.disk_usage(mount)
        return u.total, u.used
    except OSError:
        return None


def oeffnen(pfad, mount=None):
    if not mount:
        r = subprocess.run(["udisksctl", "mount", "-b", pfad], capture_output=True, text=True, timeout=30)
        text = r.stdout + r.stderr
        if " at " in text:
            mount = text.split(" at ", 1)[1].strip().rstrip(".").strip("`'")
        else:
            subprocess.run(["kdialog", "--error", "Das Laufwerk konnte nicht geöffnet werden.\n\n" + text.strip()])
            return
    subprocess.Popen(["dolphin", "--new-window", mount])


def entfernen(l):
    """Sicher entfernen: erst aushaengen, dann den Stick abschalten."""
    if l["mount"]:
        r = subprocess.run(["udisksctl", "unmount", "-b", l["pfad"]], capture_output=True, text=True, timeout=60)
        if r.returncode != 0:
            subprocess.run(["kdialog", "--error", "Der Stick wird noch benutzt. Schließen Sie bitte zuerst alle Fenster und Programme, die darauf zugreifen.\n\n" + r.stderr.strip()])
            return
    subprocess.run(["udisksctl", "power-off", "-b", l["platte"]], capture_output=True, text=True, timeout=30)
    subprocess.run(["kdialog", "--passivepopup", "Sie können den Stick jetzt abziehen.", "5"])


def formatieren(l):
    if subprocess.run(["kdialog", "--warningyesno", "Beim Formatieren von \"%s\" gehen ALLE Daten darauf verloren.\n\nDas Formatierungsprogramm jetzt öffnen?" % l["name"]]).returncode == 0:
        if l["mount"]:
            subprocess.run(["udisksctl", "unmount", "-b", l["pfad"]], capture_output=True, text=True, timeout=60)
        subprocess.Popen(["partitionmanager"])


def eigenschaften(l):
    b = belegung(l["mount"])
    text = "Name: %s\nGröße: %s\nDateisystem: %s" % (l["name"], groesse(l["groesse"]), l["fs"])
    if b:
        text += "\nBelegt: %s\nFrei: %s" % (groesse(b[1]), groesse(b[0] - b[1]))
    subprocess.run(["kdialog", "--title", "Eigenschaften", "--msgbox", text])


def wache():
    """Merkt sich die beim Start vorhandenen Laufwerke und oeffnet jedes neue externe Laufwerk."""
    bekannt = {l["pfad"] for l in laufwerke()}
    while True:
        time.sleep(2)
        jetzt = {l["pfad"]: l for l in laufwerke()}
        for pfad, l in jetzt.items():
            if pfad not in bekannt:
                bekannt.add(pfad)
                if l["extern"]:
                    time.sleep(1)
                    oeffnen(pfad, l["mount"])
        bekannt &= set(jetzt)  # entfernte Laufwerke vergessen, damit ein erneutes Einstecken wieder öffnet


def selftest():
    beispiel = {"blockdevices": [
        {"name": "sda", "path": "/dev/sda", "type": "disk", "size": 500107862016, "hotplug": False, "rm": False, "tran": "sata", "children": [
            {"name": "sda1", "path": "/dev/sda1", "type": "part", "size": 104857600, "fstype": "vfat", "parttype": "c12a7328-f81f-11d2-ba4b-00a0c93ec93b"},
            {"name": "sda2", "path": "/dev/sda2", "type": "part", "size": 400000000000, "fstype": "ntfs", "label": "Windows", "parttype": "ebd0a0a2-b9e5-4433-87c0-68b6b72699c7"},
            {"name": "sda3", "path": "/dev/sda3", "type": "part", "size": 90000000000, "fstype": "ext4", "mountpoint": "/", "parttype": "0fc63daf"}]},
        {"name": "sdb", "path": "/dev/sdb", "type": "disk", "size": 16000000000, "hotplug": True, "rm": True, "tran": "usb", "children": [
            {"name": "sdb1", "path": "/dev/sdb1", "type": "part", "size": 16000000000, "fstype": "exfat", "label": "STICK"}]},
        {"name": "loop0", "path": "/dev/loop0", "type": "loop", "size": 1, "fstype": "squashfs"}]}
    l = laufwerke(beispiel)
    assert [x["name"] for x in l] == ["Windows", "SyZ OS", "STICK"], l
    assert [x["extern"] for x in l] == [False, False, True]
    assert groesse(400000000000) == "400,0 GB" and groesse(16000000000) == "16,0 GB"
    print("ARBEITSPLATZ-OK")


def fenster():
    from PyQt6.QtCore import Qt, QTimer
    from PyQt6.QtGui import QIcon
    from PyQt6.QtWidgets import (QApplication, QFrame, QMenu, QHBoxLayout, QLabel, QProgressBar, QScrollArea, QVBoxLayout, QWidget)

    app = QApplication(sys.argv)
    win = QWidget()
    win.setWindowTitle("Arbeitsplatz")
    win.setWindowIcon(QIcon.fromTheme("computer"))
    win.resize(760, 560)
    app.setStyleSheet("QLabel#titel{font-size:20pt;font-weight:bold} QLabel#gruppe{font-size:13pt;font-weight:bold;margin-top:12px}"
                      "QFrame#zeile{border:1px solid transparent;border-radius:6px} QFrame#zeile:hover{background:palette(midlight);border-color:palette(mid)}")
    aussen = QVBoxLayout(win)
    t = QLabel("Arbeitsplatz")
    t.setObjectName("titel")
    aussen.addWidget(t)
    hinweis = QLabel("Doppelklick auf ein Laufwerk, um hineinzuschauen.")
    aussen.addWidget(hinweis)
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    aussen.addWidget(scroll)
    stand = {"schluessel": None}

    class Zeile(QFrame):
        def __init__(self, l):
            super().__init__()
            self.l = l
            self.setObjectName("zeile")
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            h = QHBoxLayout(self)
            sym = QLabel()
            sym.setPixmap(QIcon.fromTheme("drive-removable-media-usb" if l["extern"] else "drive-harddisk").pixmap(48, 48))
            h.addWidget(sym)
            v = QVBoxLayout()
            n = QLabel("%s" % l["name"])
            n.setStyleSheet("font-size:12pt;font-weight:bold")
            v.addWidget(n)
            b = belegung(l["mount"])
            if b:
                balken = QProgressBar()
                balken.setTextVisible(False)
                balken.setMaximum(1000)
                balken.setValue(int(1000 * b[1] / max(1, b[0])))
                v.addWidget(balken)
                v.addWidget(QLabel("%s frei von %s" % (groesse(b[0] - b[1]), groesse(b[0]))))
            else:
                v.addWidget(QLabel("%s (Doppelklick zum Öffnen)" % groesse(l["groesse"])))
            h.addLayout(v, 1)

        def mouseDoubleClickEvent(self, e):
            oeffnen(self.l["pfad"], self.l["mount"])

        def contextMenuEvent(self, e):
            m = QMenu(self)
            a_oeffnen = m.addAction("Öffnen")
            a_weg = m.addAction("Sicher entfernen") if self.l["extern"] else None
            a_format = m.addAction("Formatieren …")
            a_eig = m.addAction("Eigenschaften")
            wahl = m.exec(e.globalPos())
            if wahl is a_oeffnen:
                oeffnen(self.l["pfad"], self.l["mount"])
            elif a_weg is not None and wahl is a_weg:
                entfernen(self.l)
            elif wahl is a_format:
                formatieren(self.l)
            elif wahl is a_eig:
                eigenschaften(self.l)

    def neu_zeichnen():
        liste = laufwerke()
        schluessel = [(l["pfad"], l["mount"]) for l in liste]
        if schluessel == stand["schluessel"]:
            return
        stand["schluessel"] = schluessel
        inhalt = QWidget()
        v = QVBoxLayout(inhalt)
        for titel, extern in (("Festplatten", False), ("USB-Sticks und andere Speichermedien", True)):
            gruppe = [l for l in liste if l["extern"] == extern]
            if not gruppe:
                continue
            g = QLabel(titel)
            g.setObjectName("gruppe")
            v.addWidget(g)
            for l in gruppe:
                v.addWidget(Zeile(l))
        v.addStretch(1)
        scroll.setWidget(inhalt)

    neu_zeichnen()
    zeit = QTimer()
    zeit.timeout.connect(neu_zeichnen)
    zeit.start(3000)
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    elif "--wache" in sys.argv:
        wache()
    else:
        fenster()
