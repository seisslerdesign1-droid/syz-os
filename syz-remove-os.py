#!/usr/bin/env python3
"""SyZ OS entfernen: nur wenn SyZ OS neben Windows installiert ist. Danach startet der PC wieder nur noch Windows."""
import json
import os
import re
import subprocess
import sys

TITEL = "SyZ OS entfernen"


def sh(*cmd):
    return subprocess.run(cmd, capture_output=True, text=True).stdout


def parse_efi(text):
    """efibootmgr-Ausgabe -> Liste (Nummer, Name)."""
    return [(m.group(1), m.group(2).strip()) for m in re.finditer(r"^Boot([0-9A-Fa-f]{4})\*?\s+(.*)$", text, re.M)]


def windows_eintrag(eintraege):
    for nr, name in eintraege:
        if "windows boot manager" in name.lower():
            return nr
    return None


def eigene_eintraege(eintraege):
    return [nr for nr, name in eintraege
            if re.match(r"(debian|syz)", name.lower())]


def blockgeraete(lsblk_json):
    """Flache Liste aller Partitionen mit Platte und Nummer."""
    out = []
    for disk in lsblk_json.get("blockdevices", []):
        for p in disk.get("children", []) or []:
            out.append({"name": p["name"], "disk": disk["name"], "fstype": p.get("fstype") or "",
                        "mounts": [m for m in (p.get("mountpoints") or []) if m]})
    return out


def hat_windows(parts):
    return any(p["fstype"].lower() in ("ntfs", "bitlocker") for p in parts)


def zu_loeschen(parts, swaps=()):
    """Nur Partitionen von SyZ OS: Root, /home, /boot (nicht die EFI-Partition, die gehoert auch Windows), Swap."""
    ergebnis = []
    for p in parts:
        mounts = p["mounts"]
        eigen = p["name"] in swaps or "[SWAP]" in mounts or any(m in ("/", "/home", "/boot") for m in mounts)
        if eigen and p["fstype"].lower() not in ("ntfs", "vfat"):
            ergebnis.append(p)
    return ergebnis


def partnummer(name):
    try:
        return int(open("/sys/class/block/%s/partition" % name).read())
    except OSError:
        return None


def kd(*args):
    return subprocess.run(["kdialog", "--title", TITEL] + list(args)).returncode


def benutzerteil():
    if "boot=live" in open("/proc/cmdline").read():
        kd("--msgbox", "Das geht nur bei einem installierten SyZ OS, nicht vom Stick.")
        return 1
    parts = blockgeraete(json.loads(sh("lsblk", "-J", "-o", "NAME,FSTYPE,MOUNTPOINTS")))
    eintraege = parse_efi(sh("efibootmgr"))
    if not (windows_eintrag(eintraege) and hat_windows(parts)):
        kd("--msgbox", "SyZ OS ist hier nicht neben Windows installiert. Zum Schutz Ihrer Dateien wird nichts entfernt.")
        return 1
    if kd("--warningyesno", "SyZ OS wird komplett von diesem PC entfernt.\n\nAlle Dateien in SyZ OS (auch Ihre Dokumente und Bilder dort) sind danach gelöscht. Windows und seine Dateien bleiben erhalten, und der PC startet danach wieder nur noch Windows.\n\nWollen Sie SyZ OS jetzt entfernen?") != 0:
        return 0
    if kd("--warningyesno", "Letzte Sicherheitsfrage: Haben Sie alles gesichert, was Sie aus SyZ OS behalten wollen? Das Entfernen kann nicht rückgängig gemacht werden.") != 0:
        return 0
    return subprocess.run(["pkexec", os.path.abspath(sys.argv[0]), "--do"]).returncode


def entfernen():
    parts = blockgeraete(json.loads(sh("lsblk", "-J", "-o", "NAME,FSTYPE,MOUNTPOINTS")))
    eintraege = parse_efi(sh("efibootmgr"))
    win = windows_eintrag(eintraege)
    if not win or not hat_windows(parts):
        print("Windows nicht gefunden - Abbruch")
        return 1
    swaps = [l.split()[0].replace("/dev/", "") for l in open("/proc/swaps").read().splitlines()[1:]]
    weg = zu_loeschen(parts, swaps)
    if not any("/" in p["mounts"] for p in weg):
        print("Systempartition nicht gefunden - Abbruch")
        return 1
    # 1. Windows zuerst starten, eigene Starteintraege loeschen
    for nr in eigene_eintraege(eintraege):
        subprocess.run(["efibootmgr", "-B", "-b", nr])
    rest = [nr for nr, _ in parse_efi(sh("efibootmgr")) if nr != win]
    subprocess.run(["efibootmgr", "-o", ",".join([win] + rest)])
    subprocess.run(["rm", "-rf", "/boot/efi/EFI/debian", "/boot/efi/EFI/syz"])
    # 2. Werkzeuge in den Arbeitsspeicher holen, dann Partitionen loeschen (Eintraege der Partitionstabelle)
    sfdisk = subprocess.run(["which", "sfdisk"], capture_output=True, text=True).stdout.strip()
    subprocess.run(["cp", sfdisk, "/dev/shm/sfdisk"])
    subprocess.run(["sync"])
    for p in weg:
        nr = partnummer(p["name"])
        if nr:
            subprocess.run(["dd", "if=/dev/zero", "of=/dev/" + p["name"], "bs=1M", "count=4", "conv=notrunc"], capture_output=True)
            subprocess.run(["/dev/shm/sfdisk", "--delete", "/dev/" + p["disk"], str(nr)])
    subprocess.run(["sync"])
    open("/proc/sys/kernel/sysrq", "w").write("1")
    open("/proc/sysrq-trigger", "w").write("b")
    return 0


def selftest():
    efi = "BootCurrent: 0001\nBootOrder: 0001,0000\nBoot0000* Windows Boot Manager\tHD(1,GPT)\nBoot0001* debian\tHD(1,GPT)\nBoot0002* UEFI: USB\n"
    e = parse_efi(efi)
    assert windows_eintrag(e) == "0000" and eigene_eintraege(e) == ["0001"], e
    lsb = {"blockdevices": [{"name": "sda", "children": [
        {"name": "sda1", "fstype": "vfat", "mountpoints": ["/boot/efi"]},
        {"name": "sda2", "fstype": "ntfs", "mountpoints": [None]},
        {"name": "sda3", "fstype": "ext4", "mountpoints": ["/"]},
        {"name": "sda4", "fstype": "swap", "mountpoints": ["[SWAP]"]}]}]}
    p = blockgeraete(lsb)
    assert hat_windows(p)
    assert [x["name"] for x in zu_loeschen(p)] == ["sda3", "sda4"]
    print("ENTFERNEN-OK")
    return 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    sys.exit(entfernen() if "--do" in sys.argv else benutzerteil())
