#!/usr/bin/env python3
"""SyZOS-entfernen: loescht SyZ OS unter Windows von der Platte und gibt den Platz an C: zurueck.

Laeuft unter Windows (als .exe vom Stick, mit Admin-Rechten). Windows ist dabei entsperrt, BitLocker stoert nicht.
Angefasst werden nur Partitionen mit Linux-Typ auf festen Platten (nie USB-Sticks) und die Starteintraege von SyZ OS/Debian.
"""
import ctypes
import json
import os
import re
import subprocess
import sys

# GPT-Typen von Linux: Dateisystem, Swap, Home, Root x86-64
LINUX_TYPEN = {"0FC63DAF-8483-4772-8E79-3D69D8477DE4", "0657FD6D-A4AB-43C4-84E5-0933C84B4F4F",
               "933AC7E1-2EB4-4F13-B844-0E14E2AEF915", "4F68BCE3-E8CD-4DB1-96E7-FBCAF984B709"}


def human(n):
    for unit in ("Byte", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return ("%.0f %s" if unit == "Byte" else "%.1f %s") % (n, unit)
        n /= 1024.0


def linux_partitionen(partitionen, platten):
    """Nur Linux-Partitionen auf festen Platten (keine USB-Sticks). Eingabe: Listen aus PowerShell (JSON)."""
    usb = {d["Number"] for d in platten if str(d.get("BusType", "")).lower() == "usb"}
    return [p for p in partitionen
            if str(p.get("GptType", "")).strip("{}").upper() in LINUX_TYPEN and p["DiskNumber"] not in usb]


def eigene_starteintraege(bcd_text):
    """Kennungen der Firmware-Eintraege von SyZ OS/Debian aus 'bcdedit /enum firmware'."""
    ergebnis = []
    for block in re.split(r"\r?\n\r?\n", bcd_text):
        m = re.search(r"^identifier\s+(\{[0-9a-fA-F-]+\})", block, re.M)
        d = re.search(r"^description\s+(.*)$", block, re.M)
        if m and d and re.match(r"(debian|syz|ubuntu)", d.group(1).strip().lower()):
            ergebnis.append(m.group(1))
    return ergebnis


def platz_dahinter(windows, nachbarn_weg):
    """Wie viel Platz liegt direkt hinter der Windows-Partition (nach dem Loeschen)? Teil der Pruefung."""
    ende = windows["Offset"] + windows["Size"]
    return any(abs(p["Offset"] - ende) < 16 * 1024 * 1024 for p in nachbarn_weg)


def ps(befehl):
    r = subprocess.run(["powershell", "-NoProfile", "-Command", befehl], capture_output=True, text=True)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def ps_json(befehl):
    code, out = ps(befehl + " | ConvertTo-Json -Compress")
    out = out.strip()
    if not out:
        return []
    data = json.loads(out)
    return data if isinstance(data, list) else [data]


def lesen():
    platten = ps_json("Get-Disk | Select-Object Number,BusType,Size")
    parts = ps_json("Get-Partition | Select-Object DiskNumber,PartitionNumber,Size,Offset,DriveLetter,@{n='GptType';e={$_.GptType}}")
    return platten, parts


def entfernen(weg, log):
    """Loescht die Partitionen und Starteintraege und vergroessert C:. Gibt eine Meldung zurueck."""
    code, bcd = ps("bcdedit /enum firmware")
    for kennung in eigene_starteintraege(bcd):
        ps("bcdedit /delete %s" % kennung)
        log("Starteintrag entfernt: " + kennung)
    ps('bcdedit /set "{fwbootmgr}" displayorder "{bootmgr}" /addfirst')
    # Reste auf der EFI-Partition entfernen
    ps("$l=(68..90|%{[char]$_}|?{-not (Test-Path ($_+':\\'))})[0]; mountvol ($l+':') /S; "
       "Remove-Item -Recurse -Force ($l+':\\EFI\\debian'),($l+':\\EFI\\syz') -ErrorAction SilentlyContinue; mountvol ($l+':') /D")
    for p in weg:
        code, out = ps("Remove-Partition -DiskNumber %d -PartitionNumber %d -Confirm:$false" % (p["DiskNumber"], p["PartitionNumber"]))
        if code != 0:
            return "Eine Partition liess sich nicht löschen: " + out.strip()[:300]
        log("Partition gelöscht: %d.%d (%s)" % (p["DiskNumber"], p["PartitionNumber"], human(p["Size"])))
    code, out = ps("$m=Get-PartitionSupportedSize -DriveLetter C; $c=(Get-Partition -DriveLetter C).Size; "
                   "if ($m.SizeMax -gt $c + 64MB) { Resize-Partition -DriveLetter C -Size $m.SizeMax; 'VERGROESSERT' } else { 'KEIN-PLATZ' }")
    if "VERGROESSERT" in out:
        return "SyZ OS ist entfernt und C: ist jetzt größer. Der PC startet ab jetzt nur noch Windows."
    return ("SyZ OS ist entfernt und der PC startet nur noch Windows. Der frei gewordene Platz liegt aber nicht direkt hinter C: "
            "(z. B. wegen einer Wiederherstellungspartition) und wurde deshalb nicht automatisch zugeordnet.")


def ist_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def gui():
    import tkinter as tk
    from tkinter import messagebox
    if os.name == "nt" and not ist_admin():
        ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, " ".join('"%s"' % a for a in sys.argv), None, 1)
        return
    root = tk.Tk()
    root.title("SyZ OS entfernen")
    root.geometry("560x420")
    platten, parts = lesen()
    weg = linux_partitionen(parts, platten)
    text = tk.Label(root, justify="left", wraplength=520, font=("Segoe UI", 11), anchor="w")
    text.pack(padx=20, pady=16, fill="x")
    box = tk.Text(root, height=9, font=("Consolas", 10))
    box.pack(padx=20, fill="both", expand=True)
    if not weg:
        text.config(text="Auf diesem PC wurde kein SyZ OS gefunden. Es wird nichts verändert.")
        tk.Button(root, text="Schließen", command=root.destroy).pack(pady=12)
        root.mainloop()
        return
    text.config(text="SyZ OS wird komplett von diesem PC entfernt. Alle Dateien in SyZ OS gehen dabei verloren. Windows und seine Dateien bleiben erhalten, und der frei werdende Platz wird C: zugeschlagen.\n\nDiese Partitionen werden gelöscht:")
    for p in weg:
        box.insert("end", "Platte %d, Partition %d  -  %s\n" % (p["DiskNumber"], p["PartitionNumber"], human(p["Size"])))
    box.config(state="disabled")

    def los():
        if not messagebox.askyesno("Sicher?", "Haben Sie alles aus SyZ OS gesichert, was Sie behalten wollen? Das Entfernen kann nicht rückgängig gemacht werden."):
            return
        knopf.config(state="disabled")
        box.config(state="normal")
        box.delete("1.0", "end")
        meldung = entfernen(weg, lambda t: (box.insert("end", t + "\n"), root.update()))
        box.insert("end", "\n" + meldung)
        box.config(state="disabled")
    knopf = tk.Button(root, text="SyZ OS jetzt entfernen", command=los, font=("Segoe UI", 11, "bold"))
    knopf.pack(pady=12)
    root.mainloop()


def selftest():
    platten = [{"Number": 0, "BusType": "NVMe"}, {"Number": 1, "BusType": "USB"}]
    parts = [{"DiskNumber": 0, "PartitionNumber": 3, "Size": 100 * 2**30, "Offset": 200 * 2**30, "GptType": "{0FC63DAF-8483-4772-8E79-3D69D8477DE4}"},
             {"DiskNumber": 0, "PartitionNumber": 2, "Size": 200 * 2**30, "Offset": 0, "GptType": "{EBD0A0A2-B9E5-4433-87C0-68B6B72699C7}"},
             {"DiskNumber": 1, "PartitionNumber": 1, "Size": 2**30, "Offset": 0, "GptType": "{0FC63DAF-8483-4772-8E79-3D69D8477DE4}"}]
    weg = linux_partitionen(parts, platten)
    assert [(p["DiskNumber"], p["PartitionNumber"]) for p in weg] == [(0, 3)], weg
    assert platz_dahinter(parts[1], weg)
    bcd = ("Firmware-Startmanager\n---\nidentifier {fwbootmgr}\n\nFirmwareanwendung (101fffff)\n---\nidentifier {aaaa-1111}\n"
           "description debian\n\nFirmwareanwendung (101fffff)\n---\nidentifier {bbbb-2222}\ndescription Windows Boot Manager\n")
    assert eigene_starteintraege(bcd) == ["{aaaa-1111}"], eigene_starteintraege(bcd)
    assert human(1536) == "1.5 KB"
    print("ENTFERNEN-OK")
    return 0


if __name__ == "__main__":
    sys.exit(selftest() if "--selftest" in sys.argv else (gui() or 0))
