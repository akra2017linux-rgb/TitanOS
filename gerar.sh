#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
[[ $EUID -eq 0 ]] || { echo "Execute como root em Arch Linux descartável"; exit 1; }
profile=$(mktemp -d)
trap 'rm -rf "$profile"' EXIT
cp -a /usr/share/archiso/configs/releng/. "$profile/"
sed -i 's/^iso_name=.*/iso_name="titanos"/;s/^iso_label=.*/iso_label="TITANOS"/;s/^iso_publisher=.*/iso_publisher="TitanOS"/;s/^iso_application=.*/iso_application="TitanOS Live"/' "$profile/profiledef.sh"
printf '%s\n' plasma-meta sddm konsole dolphin firefox networkmanager pipewire-pulse flatpak mesa >> "$profile/packages.x86_64"
sort -u -o "$profile/packages.x86_64" "$profile/packages.x86_64"
mkdir -p "$profile/airootfs/etc/systemd/system/multi-user.target.wants" "$profile/airootfs/etc/systemd/system"
ln -sfn /usr/lib/systemd/system/NetworkManager.service "$profile/airootfs/etc/systemd/system/multi-user.target.wants/NetworkManager.service"
ln -sfn /usr/lib/systemd/system/sddm.service "$profile/airootfs/etc/systemd/system/display-manager.service"
ln -sfn /usr/lib/systemd/system/graphical.target "$profile/airootfs/etc/systemd/system/default.target"
mkdir -p "$profile/airootfs/etc/sddm.conf.d"
printf '[Autologin]\nUser=root\nSession=plasma.desktop\n' > "$profile/airootfs/etc/sddm.conf.d/90-titan-live.conf"
# A sonda só escreve na serial quando o nome SMBIOS da VM é TitanOS-CI.
units="$profile/airootfs/etc/systemd/system"
install -Dm644 ci/boot-probe.sh "$profile/airootfs/usr/local/lib/titanos/boot-probe.sh"
install -m644 ci/titanos-boot.service "$units/"
ln -sfn ../titanos-boot.service "$units/multi-user.target.wants/titanos-boot.service"
mkdir -p out
mkarchiso -v -w "$profile/work" -o "$PWD/out" "$profile"
(cd out; for iso in titanos-*.iso; do sha256sum "$iso" > "$iso.sha256"; done)
