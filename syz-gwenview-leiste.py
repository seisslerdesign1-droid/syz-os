#!/usr/bin/env python3
"""Setzt die Werkzeugleiste der Bilderanzeige (Gwenview).

Die Oberflaechenbeschreibung (gwenviewui.rc) steckt als Ressource im Programm. Dieses Skript liest sie dort aus,
ersetzt die Werkzeugleiste und legt die geaenderte Datei als vollstaendige Kopie mit gleicher Versionsnummer ab, damit
KDE sie anstelle der eingebauten verwendet."""
import glob
import os
import re
import subprocess
import sys
import zlib

LEISTE = """<ToolBar name="mainToolBar" noMerge="1" iconText="icontextright">
    <Action name="go_previous" />
    <Action name="go_next" />
    <Separator />
    <Action name="rotate_left" />
    <Action name="rotate_right" />
    <Action name="mirror" />
    <Action name="flip" />
    <Action name="crop" />
    <Separator />
    <Action name="share" />
    <Action name="fullscreen" />
    <Action name="hamburger_menu" />
  </ToolBar>"""

ZIELE = ["/etc/skel/.local/share/kxmlgui6/gwenview", "/etc/skel/.local/share/kxmlgui5/gwenview"]


def rc_finden(daten):
    """Sucht die Datei gwenviewui.rc in den Rohdaten (unkomprimiert oder zlib-komprimiert)."""
    i = daten.find(b"<!DOCTYPE kpartgui")
    while i != -1:
        j = daten.find(b"</kpartgui>", i)
        if j != -1 and b'name="gwenview"' in daten[i:j]:
            return daten[i:j + 11].decode("utf-8", "replace")
        i = daten.find(b"<!DOCTYPE kpartgui", i + 1)
    for m in re.finditer(rb"\x78[\x01\x5e\x9c\xda]", daten):
        try:
            d = zlib.decompressobj().decompress(daten[m.start():m.start() + 300000], 300000)
        except zlib.error:
            continue
        if b"kpartgui" in d[:600] and b'name="gwenview"' in d and b"</kpartgui>" in d:
            return d[:d.find(b"</kpartgui>") + 11].decode("utf-8", "replace")
    for m in re.finditer(rb"\x28\xb5\x2f\xfd", daten):
        try:
            p = subprocess.run(["zstd", "-dc"], input=daten[m.start():m.start() + 300000], capture_output=True, timeout=20)
        except (OSError, subprocess.SubprocessError):
            return None
        d = p.stdout
        if b"kpartgui" in d[:600] and b'name="gwenview"' in d and b"</kpartgui>" in d:
            return d[:d.find(b"</kpartgui>") + 11].decode("utf-8", "replace")
    return None


def leiste_ersetzen(rc):
    neu, n = re.subn(r'<ToolBar name="mainToolBar".*?</ToolBar>', LEISTE, rc, count=1, flags=re.S)
    return neu if n else None


def main():
    kandidaten = ["/usr/bin/gwenview"] + sorted(glob.glob("/usr/lib/*/libgwenview*") + glob.glob("/usr/lib/*/gwenview/*"))
    for pfad in kandidaten:
        if not os.path.isfile(pfad):
            continue
        rc = rc_finden(open(pfad, "rb").read())
        if rc:
            neu = leiste_ersetzen(rc)
            version = re.search(r'version="(\d+)"', rc)
            print("GWENVIEW-RC GEFUNDEN in", pfad, "Version", version.group(1) if version else "?", "Leiste:", bool(neu))
            if not neu:
                return 1
            for ziel in ZIELE:
                os.makedirs(ziel, exist_ok=True)
                open(os.path.join(ziel, "gwenviewui.rc"), "w", encoding="utf-8").write(neu)
                print("GWENVIEW-LEISTE GESCHRIEBEN:", ziel)
            return 0
    print("GWENVIEW-RC NICHT GEFUNDEN in:", kandidaten)
    return 1


def selftest():
    rc = ('<?xml version="1.0"?>\n<!DOCTYPE kpartgui SYSTEM "kpartgui.dtd">\n<kpartgui name="gwenview" version="71">\n'
          '<MenuBar><Menu name="file"><Action name="x"/></Menu></MenuBar>\n'
          '<ToolBar name="mainToolBar" noMerge="1">\n<Action name="go_start_page"/>\n<Action name="browse"/>\n</ToolBar>\n</kpartgui>\n')
    # unkomprimiert eingebettet
    assert rc_finden(b"\x00" * 50 + rc.encode() + b"\x01" * 50) == rc.strip() or "gwenview" in rc_finden(b"\x00" * 50 + rc.encode())
    # zlib-komprimiert eingebettet, mit Laengenvorsatz wie bei Qt-Ressourcen
    blob = os.urandom(200) + len(rc).to_bytes(4, "big") + zlib.compress(rc.encode()) + os.urandom(300)
    gefunden = rc_finden(blob)
    assert gefunden and 'version="71"' in gefunden and "browse" in gefunden
    neu = leiste_ersetzen(gefunden)
    assert neu and "rotate_left" in neu and "go_start_page" not in neu and "<Menu name=\"file\">" in neu and 'version="71"' in neu
    if subprocess.run(["which", "zstd"], capture_output=True).returncode == 0:
        z = subprocess.run(["zstd", "-c"], input=rc.encode(), capture_output=True).stdout
        g = rc_finden(os.urandom(100) + len(rc).to_bytes(4, "big") + z + os.urandom(100))
        assert g and 'version="71"' in g
    assert rc_finden(b"nichts hier") is None
    print("GWENVIEW-LEISTE-OK")


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else sys.exit(main())
