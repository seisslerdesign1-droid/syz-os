#!/usr/bin/env python3
"""Zeigt einmal einen Tipp, wenn nach dem Start ein Bluetooth-USB-Stick eingesteckt wird."""
import os
import subprocess
import sys
import time

TEXT = ("Bluetooth-Stick erkannt.\n\nFalls Ihr Gerät nicht gefunden wird, stecken Sie den Bluetooth-Stick in einen anderen "
        "Anschluss, am besten USB 2, oder entfernen Sie ihn mit einem Verlängerungskabel weiter weg vom Gerät, "
        "damit das Signal nicht gestört wird.")


def usb_adapter(basis="/sys/class/bluetooth"):
    try:
        namen = [n for n in os.listdir(basis) if n.startswith("hci") and ":" not in n]
    except OSError:
        return set()
    return {n for n in namen if "/usb" in os.path.realpath(os.path.join(basis, n))}


def gekoppelt():
    """MAC-Adressen aller gekoppelten Geraete (bluetoothctl)."""
    try:
        out = subprocess.run(["bluetoothctl", "devices", "Paired"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    return {z.split()[1] for z in out.splitlines() if z.startswith("Device ") and len(z.split()) > 1}


def verbunden():
    """Adresse -> Name aller gerade verbundenen Geraete."""
    try:
        out = subprocess.run(["bluetoothctl", "devices", "Connected"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    erg = {}
    for z in out.splitlines():
        teile = z.split(" ", 2)
        if len(teile) >= 2 and teile[0] == "Device":
            erg[teile[1]] = teile[2].strip() if len(teile) > 2 else teile[1]
    return erg


def neue(bekannt, jetzt):
    return sorted(jetzt - bekannt)


def selftest():
    assert neue({"hci0"}, {"hci0", "hci1"}) == ["hci1"]
    assert neue({"hci0"}, {"hci0"}) == []
    assert neue({"A"}, {"A", "B"}) == ["B"]
    assert neue(set(), {"X"}) == ["X"]
    assert "USB 2" in TEXT and "Verlängerungskabel" in TEXT
    print("BTHINWEIS-OK")


def main():
    bekannt = usb_adapter()
    gek = gekoppelt()
    verb = verbunden()
    while True:
        time.sleep(3)
        jetzt = usb_adapter()
        if neue(bekannt, jetzt):
            time.sleep(2)
            subprocess.run(["kdialog", "--title", "Bluetooth", "--msgbox", TEXT])
        bekannt = jetzt
        neu = gekoppelt()
        if neu is not None and gek is not None and neue(gek, neu):
            subprocess.Popen(["dolphin", "--new-window", "bluetooth:/"])   # nach dem Koppeln gleich das Geraetefenster zeigen
        if neu is not None:
            gek = neu
        v = verbunden()
        if v is not None and verb is not None:
            for adr in neue(set(verb), set(v)):
                subprocess.Popen(["kdialog", "--title", "Bluetooth", "--passivepopup", "Verbunden: %s" % v[adr], "6"])
        if v is not None:
            verb = v


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main()
