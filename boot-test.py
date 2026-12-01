#!/usr/bin/env python3
"""Startet das ISO in einem virtuellen PC und macht Bildschirmfotos."""
import os
import socket
import subprocess
import sys
import time

iso, out = sys.argv[1], os.path.abspath(sys.argv[2])


def run(name, extra, times):
    sock = "/tmp/mon-" + name
    cmd = ["qemu-system-x86_64", "-accel", "kvm", "-accel", "tcg", "-cpu", "max", "-m", "6144", "-smp", "4",
           "-cdrom", iso, "-boot", "d", "-vga", "none", "-device", "virtio-vga", "-display", "none",
           "-nic", "user,model=virtio-net-pci", "-monitor", "unix:" + sock + ",server,nowait"]
    machine = subprocess.Popen(cmd + extra)
    start = time.time()
    try:
        for t in times:
            time.sleep(max(0, start + t - time.time()))
            picture = "%s/start-%s-%03d.ppm" % (out, name, t)
            monitor = socket.socket(socket.AF_UNIX)
            monitor.connect(sock)
            monitor.sendall(("screendump " + picture + chr(10)).encode())
            time.sleep(2)
            monitor.close()
            if os.path.exists(picture):
                subprocess.run(["convert", picture, picture[:-3] + "png"], check=False)
                os.remove(picture)
                print("Foto", name, t, "s")
    finally:
        machine.kill()
        machine.wait()


run("uefi", ["-bios", "/usr/share/ovmf/OVMF.fd"], [8, 14, 20, 30, 45, 70, 120, 240, 330])
run("bios", [], [6, 12, 45])
