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


def neue(bekannt, jetzt):
    return sorted(jetzt - bekannt)


def selftest():
    assert neue({"hci0"}, {"hci0", "hci1"}) == ["hci1"]
    assert neue({"hci0"}, {"hci0"}) == []
    assert "USB 2" in TEXT and "Verlängerungskabel" in TEXT
    print("BTHINWEIS-OK")


def main():
    bekannt = usb_adapter()
    while True:
        time.sleep(3)
        jetzt = usb_adapter()
        if neue(bekannt, jetzt):
            time.sleep(2)
            subprocess.run(["kdialog", "--title", "Bluetooth", "--msgbox", TEXT])
        bekannt = jetzt


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main()
