#!/usr/bin/env bash
# Executado por Calamares dentro do novo sistema, após a confirmação e a cópia.
set -euo pipefail
[[ -e /etc/titanos-live && ! -e /run/archiso/bootmnt/arch/x86_64/airootfs.sfs ]]
[[ $(stat -c %d /) != "$(stat -c %d /proc/1/root/.)" ]] || {
    echo 'Instalação interrompida fora da raiz de destino.' >&2
    exit 1
}
passwd -l root
cd /etc/systemd/system
rm -f multi-user.target.wants/{choose-mirror,pacman-init,titanos-boot,livecd-talk}.service \
    sound.target.wants/livecd-alsa-unmuter.service \
    getty@tty1.service.d/autologin.conf \
    {choose-mirror,pacman-init,livecd-talk,livecd-alsa-unmuter,titanos-boot}.service \
    etc-pacman.d-gnupg.mount systemd-journald.service.d/volatile-storage.conf
rm -f /etc/sddm.conf.d/90-titan-live.conf /etc/mkinitcpio.conf.d/archiso.conf \
    /etc/ssh/sshd_config.d/10-archiso.conf /etc/systemd/logind.conf.d/do-not-suspend.conf \
    /etc/systemd/system-generators/systemd-gpt-auto-generator \
    /root/.automated_script.sh /root/.zlogin /root/.config/autostart/titanos-*.desktop \
    /usr/share/applications/titanos-{instalar,inicio}.desktop /usr/local/lib/titanos/boot-probe.sh
cd /
# Archiso limpa /boot antes de compactar. Restaurar o kernel para o mkinitcpio.
kernels=(/usr/lib/modules/*/vmlinuz)
[[ ${#kernels[@]} == 1 && -f ${kernels[0]} ]]
install -Dm644 "${kernels[0]}" /boot/vmlinuz-linux
test -f /etc/mkinitcpio.d/linux.preset
cat >> /etc/default/grub <<'EOF'
GRUB_DISTRIBUTOR="TitanOS"
GRUB_DISABLE_OS_PROBER=false
GRUB_TIMEOUT=8
GRUB_BACKGROUND="/usr/share/wallpapers/TitanOS/eclipse.jpg"
EOF
pacman-key --init
pacman-key --populate archlinux
rm -f /etc/titanos-live
