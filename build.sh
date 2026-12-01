#!/bin/bash
# Baut das SyZ-OS-Live-ISO (laeuft als root in einem Debian-13-Container)
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
SRC=$(cd "$(dirname "$0")" && pwd)

sed -i 's/^Components: .*/Components: main contrib non-free non-free-firmware/' /etc/apt/sources.list.d/debian.sources
dpkg --add-architecture i386
apt-get update
apt-get install -y live-build librsvg2-bin wget ca-certificates

PACKAGES="
kde-plasma-desktop sddm sddm-theme-breeze plasma-nm plasma-pa powerdevil bluedevil kscreen
plasma-systemmonitor plasma-firewall ufw plasma-discover plasma-discover-backend-flatpak
plasma-discover-backend-fwupd flatpak fwupd xdg-desktop-portal-kde xdg-user-dirs
dolphin konsole kate kcalc gwenview kde-spectacle okular ark partitionmanager kinfocenter
firefox-esr firefox-esr-l10n-de thunderbird thunderbird-l10n-de vlc timeshift
unattended-upgrades network-manager wpasupplicant wireless-regdb bluez usb-modeswitch
udisks2 ntfs-3g exfatprogs dosfstools
print-manager cups system-config-printer printer-driver-all ipp-usb sane-airscan simple-scan
calamares calamares-settings-debian plymouth plymouth-themes
locales task-german task-german-desktop task-german-kde-desktop
pipewire-audio fonts-noto-core fonts-noto-color-emoji fonts-liberation
firmware-linux firmware-linux-nonfree firmware-misc-nonfree firmware-amd-graphics
firmware-intel-graphics firmware-intel-misc firmware-intel-sound firmware-sof-signed
firmware-iwlwifi firmware-realtek firmware-atheros firmware-brcm80211 firmware-mediatek
intel-microcode amd64-microcode mesa-vulkan-drivers mesa-va-drivers intel-media-va-driver
xserver-xorg-video-all
"

MISSING=""
for p in $PACKAGES wine wine64 wine32:i386 winetricks; do
  apt-cache show "$p" >/dev/null 2>&1 || MISSING="$MISSING $p"
done
if [ -n "$MISSING" ]; then
  echo "FEHLENDE PAKETE:$MISSING"
  exit 1
fi

rm -rf "$SRC/build" "$SRC/out"
mkdir -p "$SRC/build" "$SRC/out"
cd "$SRC/build"

lb config noauto \
  --distribution trixie \
  --architectures amd64 \
  --binary-images iso-hybrid \
  --archive-areas "main contrib non-free non-free-firmware" \
  --debian-installer none \
  --firmware-chroot true \
  --firmware-binary true \
  --iso-volume SYZOS \
  --iso-application "SyZ OS" \
  --bootappend-live "boot=live components quiet splash locales=de_DE.UTF-8 keyboard-layouts=de timezone=Europe/Berlin hostname=syz-os username=syz user-fullname=SyZ"

mkdir -p config/package-lists config/hooks/normal
echo $PACKAGES | tr ' ' '\n' > config/package-lists/syz.list.chroot

INC=config/includes.chroot_after_packages
mkdir -p $INC/usr/share/icons/hicolor/scalable/apps $INC/usr/share/wallpapers/syz $INC/usr/share/syz
mkdir -p $INC/etc/skel/Desktop $INC/etc/skel/Downloads $INC/etc/skel/Fotos $INC/etc/skel/Videos $INC/etc/skel/Dokumente $INC/etc/skel/Musik $INC/etc/skel/.config
mkdir -p $INC/etc/xdg/autostart $INC/etc/apt/apt.conf.d $INC/etc/flatpak/remotes.d $INC/etc/sddm.conf.d $INC/usr/local/bin $INC/usr/share/applications

# Logo und Hintergrundbild
cp "$SRC/logo.svg" $INC/usr/share/icons/hicolor/scalable/apps/syz-logo.svg
rsvg-convert -w 160 -h 160 "$SRC/logo.svg" -o $INC/usr/share/syz/logo.png
LOGOPATH=$(sed -n 's/.* d="\([^"]*\)".*/\1/p' "$SRC/logo.svg")
cat > /tmp/wallpaper.svg <<EOF
<svg xmlns="http://www.w3.org/2000/svg" width="3840" height="2160" viewBox="0 0 3840 2160">
<defs>
<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#0b1020"/><stop offset="1" stop-color="#05070d"/></linearGradient>
<radialGradient id="a" cx="0.5" cy="0.5" r="0.5"><stop offset="0" stop-color="#2dd4bf" stop-opacity="0.45"/><stop offset="1" stop-color="#2dd4bf" stop-opacity="0"/></radialGradient>
<radialGradient id="b" cx="0.5" cy="0.5" r="0.5"><stop offset="0" stop-color="#6366f1" stop-opacity="0.40"/><stop offset="1" stop-color="#6366f1" stop-opacity="0"/></radialGradient>
</defs>
<rect width="3840" height="2160" fill="url(#bg)"/>
<ellipse cx="2800" cy="500" rx="1700" ry="1200" fill="url(#a)"/>
<ellipse cx="800" cy="1800" rx="1800" ry="1200" fill="url(#b)"/>
<g transform="translate(1536,696) scale(1.5)" opacity="0.9"><path fill="#ffffff" fill-rule="evenodd" d="$LOGOPATH"/></g>
</svg>
EOF
rsvg-convert /tmp/wallpaper.svg -o $INC/usr/share/wallpapers/syz/wallpaper.png

# Appstore: Flathub
wget -O $INC/etc/flatpak/remotes.d/flathub.flatpakrepo https://dl.flathub.org/repo/flathub.flatpakrepo

# Ordner
cat > $INC/etc/skel/.config/user-dirs.dirs <<'EOF'
XDG_DESKTOP_DIR="$HOME/Desktop"
XDG_DOWNLOAD_DIR="$HOME/Downloads"
XDG_PICTURES_DIR="$HOME/Fotos"
XDG_VIDEOS_DIR="$HOME/Videos"
XDG_DOCUMENTS_DIR="$HOME/Dokumente"
XDG_MUSIC_DIR="$HOME/Musik"
XDG_TEMPLATES_DIR="$HOME/"
XDG_PUBLICSHARE_DIR="$HOME/"
EOF
echo de_DE > $INC/etc/skel/.config/user-dirs.locale

cat > $INC/etc/skel/Desktop/arbeitsplatz.desktop <<'EOF'
[Desktop Entry]
Type=Application
Name=Arbeitsplatz
Icon=computer
Exec=dolphin --new-window
EOF

# Automatische Updates
cat > $INC/etc/apt/apt.conf.d/20auto-upgrades <<'EOF'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
EOF
echo 'Unattended-Upgrade::Origins-Pattern { "origin=Debian,codename=trixie-updates"; };' > $INC/etc/apt/apt.conf.d/52syz-upgrades

# Windows-Programme (.exe / .msi)
cat > $INC/usr/share/applications/syz-exe.desktop <<'EOF'
[Desktop Entry]
Type=Application
Name=Windows-Programm
Icon=wine
Exec=wine start /unix %f
NoDisplay=true
MimeType=application/x-ms-dos-executable;application/x-msdownload;application/vnd.microsoft.portable-executable;application/x-msi;
EOF
cat > $INC/etc/xdg/mimeapps.list <<'EOF'
[Default Applications]
application/x-ms-dos-executable=syz-exe.desktop
application/x-msdownload=syz-exe.desktop
application/vnd.microsoft.portable-executable=syz-exe.desktop
application/x-msi=syz-exe.desktop
x-scheme-handler/mailto=thunderbird.desktop
EOF

# Anmeldebildschirm und Systeminfo
printf '[Theme]\nCurrent=breeze\n' > $INC/etc/sddm.conf.d/syz.conf
printf '[General]\nName=SyZ OS\nVersion=0.1\nLogoPath=/usr/share/icons/hicolor/scalable/apps/syz-logo.svg\n' > $INC/etc/xdg/kcm-about-distrorc

# Aussehen beim ersten Start
cat > $INC/usr/local/bin/syz-firstrun <<'EOF'
#!/bin/sh
MARK="$HOME/.config/syz-firstrun.done"
[ -e "$MARK" ] && exit 0
sleep 8
plasma-apply-lookandfeel -a org.kde.breezedark.desktop
plasma-apply-colorscheme BreezeDark
plasma-apply-colorscheme --accent-color '#2dd4bf'
plasma-apply-wallpaperimage /usr/share/wallpapers/syz/wallpaper.png
JS='var p = panels(); for (var i = 0; i < p.length; i++) { var w = p[i].widgets(); for (var j = 0; j < w.length; j++) { if (w[j].type == "org.kde.plasma.kickoff") { w[j].currentConfigGroup = ["General"]; w[j].writeConfig("icon", "syz-logo"); } } }'
busctl --user call org.kde.plasmashell /PlasmaShell org.kde.PlasmaShell evaluateScript s "$JS" && touch "$MARK"
EOF
cat > $INC/etc/xdg/autostart/syz-firstrun.desktop <<'EOF'
[Desktop Entry]
Type=Application
Name=SyZ Einrichtung
Exec=/usr/local/bin/syz-firstrun
OnlyShowIn=KDE;
EOF

cat > config/hooks/normal/9000-syz.hook.chroot <<'EOF'
#!/bin/sh
set -e
export DEBIAN_FRONTEND=noninteractive

# Wine inklusive 32-Bit
dpkg --add-architecture i386
apt-get update
apt-get install -y wine wine64 wine32:i386 winetricks

# Firewall
sed -i 's/^ENABLED=.*/ENABLED=yes/' /etc/ufw/ufw.conf
systemctl enable ufw

# Deutsch
sed -i 's/^# *de_DE.UTF-8 UTF-8/de_DE.UTF-8 UTF-8/' /etc/locale.gen
locale-gen
update-locale LANG=de_DE.UTF-8
sed -i 's/^XKBLAYOUT=.*/XKBLAYOUT="de"/' /etc/default/keyboard || true

chmod +x /usr/local/bin/syz-firstrun
chmod +x /etc/skel/Desktop/arbeitsplatz.desktop

# Name
sed -i 's/^PRETTY_NAME=.*/PRETTY_NAME="SyZ OS 0.1"/' /usr/lib/os-release

# Appstore
STORE=/usr/share/applications/org.kde.discover.desktop
if [ -f $STORE ]; then
  sed -i '0,/^\[Desktop Action/s/^Name\(\[[^]]*\]\)\?=.*/Name\1=SyZ Store/' $STORE
  cp $STORE /etc/skel/Desktop/syz-store.desktop
  chmod +x /etc/skel/Desktop/syz-store.desktop
fi

# Installationsprogramm
for f in /usr/share/applications/*install-debian*.desktop; do
  [ -f "$f" ] && sed -i 's/^Name\(\[[^]]*\]\)\?=.*/Name\1=SyZ OS installieren/' "$f"
done
BRAND=/etc/calamares/branding/debian
if [ -f $BRAND/branding.desc ]; then
  cp /usr/share/syz/logo.png $BRAND/syz.png
  sed -i 's/^\( *\(productName\|shortProductName\|versionedName\|shortVersionedName\):\).*/\1 "SyZ OS"/' $BRAND/branding.desc
  sed -i 's/^\( *\(productLogo\|productIcon\):\).*/\1 "syz.png"/' $BRAND/branding.desc
fi

# Anmelde- und Startbildschirm
if [ -d /usr/share/sddm/themes/breeze ]; then
  printf '[General]\nbackground=/usr/share/wallpapers/syz/wallpaper.png\n' > /usr/share/sddm/themes/breeze/theme.conf.user
fi
if [ -d /usr/share/plymouth/themes/spinner ]; then
  cp /usr/share/syz/logo.png /usr/share/plymouth/themes/spinner/watermark.png
  plymouth-set-default-theme spinner
  update-initramfs -u -k all
fi
gtk-update-icon-cache -f /usr/share/icons/hicolor || true
EOF
chmod +x config/hooks/normal/9000-syz.hook.chroot

lb build

mv ./*.iso "$SRC/out/syz-os.iso"
ls -lh "$SRC/out"
