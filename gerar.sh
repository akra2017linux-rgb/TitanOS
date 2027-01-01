#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
[[ $EUID -eq 0 ]] || { echo "Execute como root em um Arch Linux descartável"; exit 1; }
profile=$(mktemp -d)
trap 'rm -rf "$profile"' EXIT
cp -a /usr/share/archiso/configs/releng/. "$profile/"
root=$profile/airootfs
units=$root/etc/systemd/system
cat >> "$profile/profiledef.sh" <<'EOF'

iso_name="titanos"
iso_label="TITANOS"
iso_publisher="TitanOS"
iso_application="TitanOS 0.3 Live"
bootmodes=('bios.syslinux' 'uefi.grub')
file_permissions["/usr/bin/calamares"]="0:0:755"
EOF

cat titanos/pacotes.txt >> "$profile/packages.x86_64"
sort -u -o "$profile/packages.x86_64" "$profile/packages.x86_64"

# Manter byte a byte as opções de descoberta da mídia do Archiso.
cp titanos/boot/bios.cfg "$profile/syslinux/archiso_sys.cfg"
cp titanos/boot/splash.png "$profile/syslinux/splash.png"
cp titanos/boot/grub.cfg "$profile/grub/grub.cfg"
mkdir -p "$profile/grub/titanos"
cp titanos/boot/{simbolo.png,theme.txt,fundo.jpg} "$profile/grub/titanos/"
sed -i -e 's/Arch Linux install medium with speakup screen reader/TitanOS com leitor de tela/g' \
    -e 's/Arch Linux install medium/Iniciar TitanOS/g' -e 's/System shutdown/Desligar/g' \
    -e 's/System restart/Reiniciar/g' -e 's/Run Memtest86+ (RAM test)/Testar memória/g' \
    -e 's/UEFI Firmware Settings/Configurações do firmware UEFI/g' "$profile/grub/loopback.cfg"

mkdir -p "$units/multi-user.target.wants" "$root/etc/sddm.conf.d"
ln -sfn /usr/lib/systemd/system/NetworkManager.service "$units/multi-user.target.wants/NetworkManager.service"
ln -sfn /usr/lib/systemd/system/sddm.service "$units/display-manager.service"
ln -sfn /usr/lib/systemd/system/graphical.target "$units/default.target"
printf '[Autologin]\nUser=root\nSession=plasma.desktop\n' > "$root/etc/sddm.conf.d/90-titan-live.conf"
# A sessão live não precisa de SSH ou de um segundo gerenciador de rede.
rm -f "$units/multi-user.target.wants/"{sshd,systemd-networkd,iwd}.service \
    "$units/sockets.target.wants/systemd-networkd.socket" \
    "$units/network-online.target.wants/systemd-networkd-wait-online.service" \
    "$units/dbus-org.freedesktop.network1.service" "$units/cloud-init.target.wants/"*.service

bash titanos/instalador/compilar.sh "$profile/instalador"
cp -a "$profile/instalador/." "$root/"
mkdir -p "$root/etc/calamares"
cp -a titanos/instalador/config/. "$root/etc/calamares/"
cp titanos/arte/titanos.png "$root/etc/calamares/branding/titanos/"
# Fail the build on the missing branding key that prevented Calamares starting.
python - "$root/etc/calamares" <<'PYCONFIG'
from pathlib import Path
import sys
import yaml
config = Path(sys.argv[1])
settings = yaml.safe_load((config / "settings.conf").read_text())
branding_dir = config / "branding" / settings["branding"]
branding = yaml.safe_load((branding_dir / "branding.desc").read_text())
assert branding["componentName"] == settings["branding"]
slides = branding["slideshow"]
assert isinstance(slides, list) and slides, "Slideshow must list existing local images"
for image in [*branding["images"].values(), *slides]:
    assert (branding_dir / image).is_file(), f"Missing branding image: {image}"
for key in ("prompt-install", "dont-chroot", "oem-setup", "disable-cancel", "disable-cancel-during-exec", "hide-back-and-next-during-exec", "quit-at-end"):
    assert isinstance(settings[key], bool), f"Invalid Calamares option: {key}"
assert settings["prompt-install"] and not settings["dont-chroot"]
print("Configuração e recursos de marca Calamares validados.")
PYCONFIG
touch "$root/etc/titanos-live"
bash titanos/desktop/configurar.sh "$root"

install -Dm644 ci/boot-probe.sh "$root/usr/local/lib/titanos/boot-probe.sh"
install -m644 ci/titanos-boot.service "$units/"
ln -sfn ../titanos-boot.service "$units/multi-user.target.wants/titanos-boot.service"
mkdir -p out
mkarchiso -v -w "$profile/work" -o "$PWD/out" "$profile"
(cd out; for iso in titanos-*.iso; do sha256sum "$iso" > "$iso.sha256"; done)
