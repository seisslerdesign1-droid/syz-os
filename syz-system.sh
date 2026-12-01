# Systemeinstellungen von SyZ OS, wird von build.sh eingebunden (Variablen: SRC, INC)

mkdir -p $INC/usr/local/sbin $INC/etc/systemd/system $INC/etc/systemd/logind.conf.d $INC/etc/udev/rules.d
mkdir -p $INC/etc/X11/xorg.conf.d $INC/etc/wireplumber/wireplumber.conf.d $INC/etc/apt/apt.conf.d
mkdir -p $INC/etc/default/grub.d $INC/etc/skel/.config $INC/etc/xdg

# ---------- Energie und Sperre: nichts schaltet von selbst ab ----------
for profil in AC Battery LowBattery; do
  printf '[%s][Display]\nDimDisplayWhenIdle=false\nTurnOffDisplayWhenIdle=false\nLockBeforeTurnOffDisplay=false\n\n' $profil
  printf '[%s][SuspendAndShutdown]\nAutoSuspendAction=0\nLidAction=0\n\n' $profil
done | tee $INC/etc/skel/.config/powerdevilrc > $INC/etc/xdg/powerdevilrc
printf '[Daemon]\nAutolock=false\nLockOnResume=false\nTimeout=0\n' | tee $INC/etc/skel/.config/kscreenlockerrc > $INC/etc/xdg/kscreenlockerrc
printf '[Login]\nIdleAction=ignore\nHandleLidSwitch=ignore\nHandleLidSwitchExternalPower=ignore\nHandleLidSwitchDocked=ignore\n' > $INC/etc/systemd/logind.conf.d/syz.conf
# Anmeldebildschirm: Bildschirm bleibt an
cat > $INC/etc/X11/xorg.conf.d/10-syz-bildschirm.conf <<'EOF'
Section "ServerFlags"
    Option "BlankTime" "0"
    Option "StandbyTime" "0"
    Option "SuspendTime" "0"
    Option "OffTime" "0"
EndSection
EOF
# Festplatten laufen weiter
cat > $INC/etc/udev/rules.d/90-syz-festplatten.rules <<'EOF'
ACTION=="add", SUBSYSTEM=="block", KERNEL=="sd[a-z]", ENV{DEVTYPE}=="disk", ATTR{queue/rotational}=="1", RUN+="/usr/sbin/hdparm -q -B 254 -S 0 /dev/%k"
EOF

# ---------- Ton: Bluetooth/USB vor Line-Ausgang vor Bildschirm ----------
cat > $INC/etc/wireplumber/wireplumber.conf.d/50-syz.conf <<'EOF'
wireplumber.settings = {
  # Programme starten immer hoerbar, ein altes "stumm" wird nicht wiederhergestellt
  node.stream.restore-props = false
}

# Eingebaute Soundkarte: Stereo-Ausgang einschalten
device.profile.priority.rules = [
  {
    matches = [ { device.name = "~alsa_card.pci-.*" } ]
    actions = {
      update-props = {
        priorities = [ "output:analog-stereo+input:analog-stereo", "output:analog-stereo" ]
      }
    }
  }
]

# Hoehere Zahl gewinnt. Nicht eingesteckte Ausgaenge werden uebersprungen.
monitor.alsa.rules = [
  {
    matches = [ { node.name = "~alsa_output.*" } ]
    actions = { update-props = { priority.session = 1500 } }
  }
  {
    matches = [ { node.name = "~alsa_output.*iec958.*" } ]
    actions = { update-props = { priority.session = 500 } }
  }
  {
    matches = [ { node.name = "~alsa_output.*hdmi.*" } ]
    actions = { update-props = { priority.session = 1000 } }
  }
  {
    matches = [ { node.name = "~alsa_output.pci-.*analog.*" } ]
    actions = { update-props = { priority.session = 2000 } }
  }
  {
    matches = [ { node.name = "~alsa_output.usb-.*" } ]
    actions = { update-props = { priority.session = 2500 } }
  }
  {
    # Spielecontroller sind keine Lautsprecher
    matches = [ { node.name = "~alsa_output.usb-Sony.*Wireless_Controller.*" } ]
    actions = { update-props = { node.disabled = true } }
  }
]

monitor.bluez.rules = [
  {
    matches = [ { node.name = "~bluez_output.*" } ]
    actions = { update-props = { priority.session = 3000 } }
  }
]
EOF

# ---------- Ohne Passwort: direkt zum Schreibtisch ----------
cat > $INC/usr/local/sbin/syz-login <<'EOF'
#!/bin/sh
# Hat der einzige Benutzer kein Passwort, wird er ohne Anmeldung angemeldet
CONF=/etc/sddm.conf.d/zz-syz-autologin.conf
users=$(awk -F: '$3 >= 1000 && $3 < 60000 && $7 !~ /(nologin|false)$/ {print $1}' /etc/passwd)
if [ "$(printf '%s\n' "$users" | grep -c .)" = 1 ]; then
  hash=$(getent shadow "$users" | cut -d: -f2)
  # Das Installationsprogramm speichert ein leeres Passwort verschluesselt, hier wird das Feld geleert
  if [ -n "$hash" ] && perl -e 'my $h = $ARGV[0]; exit((crypt("", $h) // "") eq $h ? 0 : 1)' "$hash"; then
    passwd -q -d "$users" && hash=""
  fi
  if [ -z "$hash" ]; then
    printf '[Autologin]\nUser=%s\nSession=plasma\n' "$users" > $CONF
    exit 0
  fi
fi
rm -f $CONF
EOF
cat > $INC/etc/systemd/system/syz-login.service <<'EOF'
[Unit]
Description=SyZ Anmeldung ohne Passwort
ConditionKernelCommandLine=!boot=live
After=local-fs.target
Before=display-manager.service
[Service]
Type=oneshot
ExecStart=/usr/local/sbin/syz-login
[Install]
WantedBy=multi-user.target
EOF

# ---------- Ohne Passwort: Systemaenderungen mit einem Klick auf OK bestaetigen ----------
cat > $INC/usr/local/sbin/syz-hat-passwort <<'EOF'
#!/bin/sh -p
# Aus PAM aufgerufen: Erfolg, wenn der Benutzer ein Passwort hat
feld=$(getent shadow "$PAM_USER" | cut -d: -f2)
[ -n "$feld" ]
EOF
cat > $INC/usr/local/sbin/syz-polkit <<'EOF'
#!/bin/sh
# Ohne Passwort wuerde die Rueckfrage bei Systemaenderungen sonst sofort und unsichtbar bestaetigt
set -e
SRC=/etc/pam.d/polkit-1
[ -f $SRC ] || SRC=/usr/lib/pam.d/polkit-1
test -f $SRC
grep -q '^@include common-auth' $SRC
awk '/^@include common-auth/ && !fertig {
  print "# SyZ OS: Wer kein Passwort hat, bestaetigt Systemaenderungen mit einem Klick auf OK"
  print "auth [success=2 default=ignore] pam_exec.so quiet seteuid /usr/local/sbin/syz-hat-passwort"
  print "auth optional pam_echo.so Zum Bestätigen auf OK klicken."
  print "auth requisite pam_exec.so quiet expose_authtok /bin/true"
  fertig = 1
}
{ print }' $SRC > /etc/pam.d/polkit-1.neu
mv /etc/pam.d/polkit-1.neu /etc/pam.d/polkit-1
grep -q syz-hat-passwort /etc/pam.d/polkit-1
EOF

# ---------- Startauswahl des PCs: Eintrag "SyZ OS" ----------
cat > $INC/usr/local/sbin/syz-efi <<'EOF'
#!/bin/sh
# Der Eintrag im UEFI heisst sonst nach der Grundlage des Systems
set -e
[ -d /sys/firmware/efi/efivars ] || exit 0
[ -f /boot/efi/EFI/debian/shimx64.efi ] || exit 0
entries() {
  efibootmgr | sed -n "s/^Boot\([0-9A-Fa-f]\{4\}\)\*\{0,1\} $1\(\t.*\)\{0,1\}\$/\1/p"
}
old=$(entries debian)
[ -n "$old" ] || exit 0
part=$(findmnt -no SOURCE /boot/efi | tail -n 1)
disk=$(lsblk -no PKNAME "$part")
number=$(cat "/sys/class/block/$(basename "$part")/partition")
for n in $(entries 'SyZ OS'); do efibootmgr -q -b "$n" -B; done
efibootmgr -q -c -d "/dev/$disk" -p "$number" -L 'SyZ OS' -l '\EFI\debian\shimx64.efi'
for n in $old; do efibootmgr -q -b "$n" -B; done
EOF
cat > $INC/etc/systemd/system/syz-efi.service <<'EOF'
[Unit]
Description=SyZ Starteintrag benennen
ConditionKernelCommandLine=!boot=live
ConditionPathExists=/sys/firmware/efi/efivars
After=local-fs.target
[Service]
Type=oneshot
ExecStart=/usr/local/sbin/syz-efi
[Install]
WantedBy=multi-user.target
EOF

# ---------- Epic Games Launcher aktuell halten ----------
cat > $INC/etc/systemd/system/syz-epic-update.service <<'EOF'
[Unit]
Description=Epic Games Launcher aktualisieren
ConditionPathExists=/usr/bin/EpicGamesLauncher
After=network-online.target
Wants=network-online.target
[Service]
Type=oneshot
Nice=10
IOSchedulingPriority=7
ExecStart=/usr/local/sbin/syz-epic update
EOF
cat > $INC/etc/systemd/system/syz-epic-update.timer <<'EOF'
[Unit]
Description=Epic Games Launcher taeglich pruefen
[Timer]
OnBootSec=25min
OnUnitActiveSec=24h
[Install]
WantedBy=timers.target
EOF

# ---------- Name SyZ OS, auch nach Updates ----------
cat > $INC/usr/local/sbin/syz-brand <<'EOF'
#!/bin/sh
# Setzt den Namen SyZ OS ein, laeuft beim Bau und nach jedem Paket-Update
F=/usr/lib/os-release
if [ -f $F ]; then
  sed -i -e 's|^PRETTY_NAME=.*|PRETTY_NAME="SyZ OS 0.4"|' -e 's|^NAME=.*|NAME="SyZ OS"|' \
    -e 's|^VERSION=.*|VERSION="0.4"|' \
    -e 's#^\(HOME_URL\|SUPPORT_URL\|BUG_REPORT_URL\)=.*#\1="https://github.com/seisslerdesign1-droid/syz-os"#' $F
fi
# Im Stick-Betrieb legt das Bau-Werkzeug hier zuletzt eine eigene Datei mit dem alten Namen ab
E=/etc/os-release
if [ -f $F ] && [ -f $E ] && [ ! -L $E ]; then
  zusatz=$(grep -E '^(IMAGE_ID|BUILD_ID)=' $E)
  { cat $F; [ -z "$zusatz" ] || printf '%s\n' "$zusatz"; } > $E
fi
printf 'SyZ OS \\l\n\n' > /etc/issue
printf 'SyZ OS\n' > /etc/issue.net
: > /etc/motd
[ -f /etc/update-motd.d/10-uname ] && chmod -x /etc/update-motd.d/10-uname
# Mitgelieferte Hintergrundbilder und Menueeintraege der Grundlage ausblenden
for d in /usr/share/wallpapers/*; do
  [ -e "$d" ] || [ -L "$d" ] || continue
  case "$(readlink -f "$d")" in
    /usr/share/desktop-base/*) rm -rf "$d"; continue ;;
  esac
  if [ -n "$(find "$d" -lname '*desktop-base*' 2>/dev/null | head -n 1)" ]; then rm -rf "$d"; fi
done
for f in /usr/share/applications/debian-*.desktop /usr/share/applications/calamares.desktop; do
  [ -f "$f" ] || continue
  grep -q '^NoDisplay=true' "$f" || sed -i '/^\[Desktop Entry\]/a NoDisplay=true' "$f"
done
exit 0
EOF
echo 'DPkg::Post-Invoke { "if [ -x /usr/local/sbin/syz-brand ]; then /usr/local/sbin/syz-brand; fi"; };' > $INC/etc/apt/apt.conf.d/99syz-brand
cat > $INC/etc/systemd/system/syz-name.service <<'EOF'
[Unit]
Description=SyZ Name
After=local-fs.target
Before=display-manager.service
[Service]
Type=oneshot
ExecStart=/usr/local/sbin/syz-brand
[Install]
WantedBy=multi-user.target
EOF
printf 'GRUB_CMDLINE_LINUX_DEFAULT="quiet splash loglevel=3 nowatchdog"\nGRUB_RECORDFAIL_TIMEOUT=0\n' > $INC/etc/default/grub.d/92-syz-fast.cfg
printf 'GRUB_DISTRIBUTOR="Debian"\nGRUB_BACKGROUND=""\n' > $INC/etc/default/grub.d/91-syz-name.cfg

# ---------- Installationsprogramm ----------
mkdir -p $INC/usr/share/syz/installer
cat > $INC/usr/share/syz/installer/branding.desc <<'EOF'
---
componentName:  debian
welcomeStyleCalamares: false
welcomeExpandingLogo: true
windowExpanding: normal
windowSize: 900px,600px
windowPlacement: center
sidebar: widget
navigation: widget
strings:
    productName:         "SyZ OS"
    shortProductName:    "SyZ OS"
    version:             "0.4"
    shortVersion:        "0.4"
    versionedName:       "SyZ OS 0.4"
    shortVersionedName:  "SyZ OS 0.4"
    bootloaderEntryName: "SyZ OS"
    productUrl:          "https://github.com/seisslerdesign1-droid/syz-os"
    supportUrl:          "https://github.com/seisslerdesign1-droid/syz-os"
    knownIssuesUrl:      "https://github.com/seisslerdesign1-droid/syz-os"
    releaseNotesUrl:     "https://github.com/seisslerdesign1-droid/syz-os"
images:
    productIcon:         "syz.png"
    productLogo:         "syz.png"
    productWelcome:      "welcome.png"
slideshow:               "show.qml"
slideshowAPI:            2
style:
    SidebarBackground:        "#0b1020"
    SidebarText:              "#ffffff"
    SidebarTextCurrent:       "#07101c"
    SidebarBackgroundCurrent: "#2dd4bf"
EOF
cat > $INC/usr/share/syz/installer/show.qml <<'EOF'
import QtQuick 2.0
import calamares.slideshow 1.0

Presentation {
    id: presentation
    function onActivate() { }
    function onLeave() { }

    Slide {
        Rectangle {
            width: presentation.width
            height: presentation.height
            anchors.centerIn: parent
            color: "#0b1020"
            Image {
                id: logo
                source: "syz.png"
                width: 160
                height: 160
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.verticalCenter: parent.verticalCenter
                anchors.verticalCenterOffset: -50
            }
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.top: logo.bottom
                anchors.topMargin: 28
                color: "white"
                font.pixelSize: 20
                horizontalAlignment: Text.AlignHCenter
                text: "SyZ OS wird installiert.\nBitte warten und den Stick eingesteckt lassen."
            }
        }
    }
}
EOF
cat > /tmp/welcome.svg <<EOF
<svg xmlns="http://www.w3.org/2000/svg" width="800" height="360" viewBox="0 0 800 360">
<rect width="800" height="360" rx="24" fill="#0b1020"/>
<svg x="260" y="40" width="280" height="280" viewBox="0 0 512 512">$LOGOINNER</svg>
</svg>
EOF
rsvg-convert /tmp/welcome.svg -o $INC/usr/share/syz/installer/welcome.png
rsvg-convert -w 256 -h 256 "$SRC/logo.svg" -o $INC/usr/share/syz/installer/syz.png

cat > $INC/usr/share/syz/installer/bootloader-config <<'EOF'
#!/bin/bash
# Installiert den Startlader aus den mitgelieferten Paketen, ohne Internet
set -e
CHROOT=$(mount | grep proc | grep calamares | awk '{print $3}' | sed -e "s#/proc##g")
test -n "$CHROOT"
mkdir -p "$CHROOT/tmp/syz-apt/partial"
APT=(chroot "$CHROOT" env DEBIAN_FRONTEND=noninteractive apt-get -y
     -o Dir::Etc::sourcelist=/usr/share/syz/repo.list -o Dir::Etc::sourceparts=-
     -o Dir::State::Lists=/tmp/syz-apt -o Dir::Cache::pkgcache= -o Dir::Cache::srcpkgcache= -o APT::Sandbox::User=root)
"${APT[@]}" update
if [ "$(mount | grep "$CHROOT " | cut -c -16)" = "/dev/mapper/luks" ]; then
    echo "UMASK=0077" > "$CHROOT/etc/initramfs-tools/conf.d/initramfs-permissions"
    "${APT[@]}" install cryptsetup-initramfs cryptsetup keyutils
fi
if [ -d /sys/firmware/efi/efivars ]; then
    echo " * Startlader fuer UEFI"
    "${APT[@]}" install grub-efi
else
    echo " * Startlader fuer BIOS"
    "${APT[@]}" install grub-pc
fi
rm -rf "$CHROOT/tmp/syz-apt"
# Andere Betriebssysteme im Startmenue anbieten
sed -i "s/#GRUB_DISABLE_OS_PROBER=false/GRUB_DISABLE_OS_PROBER=false/g" "$CHROOT/etc/default/grub"
chroot "$CHROOT" /usr/sbin/update-grub
EOF

cat > config/hooks/normal/9100-syz-system.hook.chroot <<'EOF'
#!/bin/bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
chmod +x /usr/local/sbin/syz-hat-passwort /usr/local/sbin/syz-polkit /usr/local/sbin/syz-login /usr/local/sbin/syz-efi /usr/local/sbin/syz-brand /usr/local/sbin/syz-epic /usr/local/bin/syz-flatpak
/usr/local/sbin/syz-polkit
cat /etc/pam.d/polkit-1
systemctl enable syz-name.service syz-login.service syz-efi.service syz-epic-update.timer
python3 -c 'import gi; gi.require_version("Flatpak", "1.0"); from gi.repository import Flatpak'

# Startlader mitliefern: Pakete liegen im System und werden bei der Installation von dort geholt
REPO=/usr/share/syz/repo
mkdir -p $REPO /tmp/syz-dl/partial
apt-get update
for pakete in "grub-efi grub-efi-amd64-signed shim-signed efibootmgr" "grub-pc" "cryptsetup-initramfs cryptsetup keyutils"; do
  apt-get -y --download-only -o Dir::Cache::archives=/tmp/syz-dl -o APT::Sandbox::User=root install $pakete
done
# Dazu die Hauptpakete, auch wenn sie beim Bauen schon installiert sind
(
  cd /tmp/syz-dl
  for p in grub-common grub2-common grub-pc grub-pc-bin grub-efi grub-efi-amd64 grub-efi-amd64-bin \
      grub-efi-amd64-signed grub-efi-amd64-unsigned shim-signed shim-signed-common shim-unsigned \
      shim-helpers-amd64-signed efibootmgr mokutil os-prober cryptsetup cryptsetup-bin cryptsetup-initramfs keyutils; do
    if apt-cache show "$p" > /dev/null 2>&1; then apt-get -o APT::Sandbox::User=root download "$p"; else echo "OHNE: $p"; fi
  done
)
cp /tmp/syz-dl/*.deb $REPO/
rm -rf /tmp/syz-dl
(cd $REPO && apt-ftparchive packages . > Packages)
echo "deb [trusted=yes] file:$REPO ./" > /usr/share/syz/repo.list
ls $REPO
# Pruefen: Reicht der mitgelieferte Vorrat ohne andere Quellen?
mkdir -p /tmp/syz-pruef/partial
OFF=(apt-get -o Dir::Etc::sourcelist=/usr/share/syz/repo.list -o Dir::Etc::sourceparts=- -o Dir::State::Lists=/tmp/syz-pruef -o Dir::Cache::pkgcache= -o Dir::Cache::srcpkgcache=)
"${OFF[@]}" update
"${OFF[@]}" install --simulate grub-efi > /dev/null
"${OFF[@]}" install --simulate grub-pc > /dev/null
"${OFF[@]}" install --simulate cryptsetup-initramfs cryptsetup keyutils > /dev/null
rm -rf /tmp/syz-pruef

# Installationsprogramm: Aussehen, Name, Passwort freiwillig
SRCI=/usr/share/syz/installer
HELPER=/usr/share/calamares/helpers/calamares-bootloader-config
test -f $HELPER
install -m 755 $SRCI/bootloader-config $HELPER
BRAND=/etc/calamares/branding/debian
test -f $BRAND/branding.desc
cp $SRCI/branding.desc $SRCI/show.qml $SRCI/syz.png $SRCI/welcome.png $BRAND/
python3 - <<'PY'
import os
import re
def edit(name, drop, add):
    path = "/etc/calamares/modules/" + name
    text = open(path).read() if os.path.exists(path) else ""
    for key in drop:
        # Schluessel samt eingerueckten Folgezeilen entfernen
        text = re.sub(r"(?m)^%s:.*\n(?:(?:[ \t]+.*|[ \t]*)\n)*" % key, "", text.rstrip("\n") + "\n")
    open(path, "w").write(text.rstrip("\n") + "\n" + add)
    print("=====", path)
    print(open(path).read())
edit("users.conf", ["passwordRequirements", "hostname", "allowWeakPasswords", "allowWeakPasswordsDefault"],
     'passwordRequirements: {}\nhostname:\n    location: EtcFile\n    writeHostsFile: true\n    template: "SyZ-PC"\n')
edit("bootloader.conf", ["efiBootloaderId"], 'efiBootloaderId: "debian"\n')
# Ohne Internet gibt es keine Ortung: dann gilt Berlin (sonst New York und amerikanische Formate)
edit("locale.conf", ["region", "zone"], 'region: "Europe"\nzone: "Berlin"\n')
PY
sed -i 's/^\( *show[A-Za-z]*Url:\).*/\1 false/' /etc/calamares/modules/welcome.conf
for f in /usr/share/applications/*install-debian*.desktop; do
  test -f "$f"
  sed -i -E '/^(Name|GenericName|Comment|Icon|Keywords)(\[[^]]*\])?=/d' "$f"
  sed -i '/^\[Desktop Entry\]/a Name=SyZ OS installieren\nGenericName=Installationsprogramm\nComment=SyZ OS auf diesem PC installieren\nIcon=syz-logo\nKeywords=installieren;installation;syz;' "$f"
  cat "$f"
done

# Startmenue auf der Festplatte: nur der Name SyZ OS, keine Textmeldungen
dpkg-divert --local --rename --divert /usr/share/syz/10_linux.original --add /etc/grub.d/10_linux
cat > /etc/grub.d/10_linux <<'WRAP'
#!/bin/sh
tmp=$(mktemp)
sed -e 's/^quiet_boot=.*/quiet_boot="1"/' \
    -e 's|OS="${GRUB_DISTRIBUTOR} GNU/Linux"|OS="SyZ OS"|' \
    -e 's/%s, with Linux %s/%s %s/g' \
    /usr/share/syz/10_linux.original > "$tmp"
sh "$tmp"
result=$?
rm -f "$tmp"
exit $result
WRAP
chmod 755 /etc/grub.d/10_linux
grep -qF 'OS="${GRUB_DISTRIBUTOR} GNU/Linux"' /usr/share/syz/10_linux.original
grep -q '^quiet_boot=' /usr/share/syz/10_linux.original

# Schneller Start: nichts mehr, was beim Einschalten nicht gebraucht wird
for unit in NetworkManager-wait-online.service e2scrub_reap.service cups-browsed.service cups.service avahi-daemon.service avahi-daemon.socket; do
  systemctl disable "$unit" 2>&1 || true
done
systemctl mask ModemManager.service 2>&1 || true
echo "== Autostart"
ls /etc/xdg/autostart
for a in print-applet org.kde.kdeconnect.daemon geoclue-demo-agent org.kde.xwaylandvideobridge pulseaudio; do
  f=/etc/xdg/autostart/$a.desktop
  [ -f "$f" ] || continue
  grep -q '^Hidden=true' "$f" || sed -i '/^\[Desktop Entry\]/a Hidden=true' "$f"
  echo "ausgeschaltet: $a"
done
/usr/local/sbin/syz-brand
grep -E 'NAME|VERSION' /usr/lib/os-release
echo "== Eintraege, die noch fremde Namen zeigen"
grep -L '^NoDisplay=true' /usr/share/applications/*.desktop | xargs grep -HE '^(Name|GenericName|Comment)(\[de\])?=.*(Debian|Linux)' || true
ls /usr/share/wallpapers
EOF
chmod +x config/hooks/normal/9100-syz-system.hook.chroot
