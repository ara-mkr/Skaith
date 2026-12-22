#!/usr/bin/env bash
# Turn dist/quAIntitative into a .deb and a .tar.gz. Called by build.sh.
set -euo pipefail
version="$1"; arch="$2"
cd "$(dirname "$0")/.."
out="dist/quAIntitative-linux-$arch"
deb_arch="$(dpkg --print-architecture)"

tar -C dist --owner=0 --group=0 -czf "$out.tar.gz" quAIntitative

root="$(mktemp -d)"; trap 'rm -rf "$root"' EXIT
chmod 755 "$root"
install -d "$root/DEBIAN" "$root/opt" "$root/usr/bin" "$root/usr/share/applications" \
  "$root/usr/share/icons/hicolor/512x512/apps" "$root/etc/apparmor.d" "$root/usr/share/doc/quaintitative"
cp -a dist/quAIntitative "$root/opt/quaintitative"
ln -s /opt/quaintitative/quAIntitative "$root/usr/bin/quaintitative"
install -m 644 linux/quaintitative.desktop "$root/usr/share/applications/"
install -m 644 linux/quaintitative.apparmor "$root/etc/apparmor.d/quaintitative"
install -m 644 brand/app-icon.png "$root/usr/share/icons/hicolor/512x512/apps/quaintitative.png"
install -m 644 ../LICENSE "$root/usr/share/doc/quaintitative/copyright"
install -m 644 ../THIRD_PARTY_NOTICES.md "$root/usr/share/doc/quaintitative/"
install -m 755 linux/postinst "$root/DEBIAN/postinst"
echo /etc/apparmor.d/quaintitative > "$root/DEBIAN/conffiles"
cat > "$root/DEBIAN/control" <<CONTROL
Package: quaintitative
Version: $version
Architecture: $deb_arch
Maintainer: quAIntitative contributors <noreply@github.com>
Installed-Size: $(du -sk "$root/opt" | cut -f1)
Depends: libnss3, libegl1, libgl1, libopengl0, libxcb-cursor0, libxcb-icccm4, libxcb-image0, libxcb-keysyms1, libxcb-randr0, libxcb-render-util0, libxcb-shape0, libxcb-util1, libxcb-xinerama0, libxcb-xkb1, libxkbcommon-x11-0, libxkbfile1, libxcomposite1, libxdamage1, libxrandr2, libxtst6, libasound2 | libasound2t64, libfontconfig1, libdbus-1-3
Recommends: libnotify-bin
Section: utils
Priority: optional
Homepage: https://github.com/ara-mkr/quAIntitative
Description: Give an AI a little money and one job: grow it
 Writes and backtests trading strategies with the AI model of your choice, and runs the ones that
 hold up on simulated money, inside hard limits. Everything stays on your computer.
CONTROL
dpkg-deb -Zzstd -z12 --root-owner-group --build "$root" "$out.deb" >/dev/null
