#!/usr/bin/env bash
# Executado pelo systemd apenas na VM marcada como TitanOS-CI.
set -uo pipefail
exec >/dev/ttyS0 2>&1
mode=bios
[[ -d /sys/firmware/efi ]] && mode=uefi
printf '\nTITANOS_BOOT %s\n' "$mode"
locale
cat /etc/os-release
cat /etc/vconsole.conf
uname -a
cat /proc/cmdline

# O autologin do perfil live atual usa root. Consulte a sessão local ativa.
plasma_ready() {
    local session kind uid bus
    session=$(loginctl show-seat seat0 -p ActiveSession --value) || return 1
    [[ -n $session ]] || return 1
    kind=$(loginctl show-session "$session" -p Type --value) || return 1
    [[ $kind == wayland || $kind == x11 ]] || return 1
    uid=$(loginctl show-session "$session" -p User --value) || return 1
    [[ $uid == 0 ]] || return 1
    bus="unix:path=/run/user/$uid/bus"
    # Não iniciar processos pelo D-Bus como efeito colateral do teste.
    busctl --address="$bus" --auto-start=no --timeout=4s call \
        org.kde.KWin /KWin org.freedesktop.DBus.Peer Ping || return 1
    busctl --address="$bus" --auto-start=no --timeout=4s call \
        org.kde.plasmashell /PlasmaShell org.freedesktop.DBus.Peer Ping || return 1
    echo "Sessão $session ($kind, uid=$uid), KWin e plasmashell responderam"
}

next_report=0
while true; do
    if plasma_ready && sleep 10 && plasma_ready; then
        echo "TITANOS_PLASMA $mode"
        exit 0
    fi
    if (( SECONDS >= next_report )); then
        printf "SDDM (%ss): " "$SECONDS"
        systemctl is-active display-manager.service
        loginctl list-sessions --no-legend
        journalctl -b --no-pager -n 30 _SYSTEMD_UNIT=sddm.service + \
            _COMM=kwin_wayland + _COMM=kwin_x11 + _COMM=plasmashell
        next_report=$((SECONDS + 45))
    fi
    sleep 5
done
