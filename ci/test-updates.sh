#!/usr/bin/env bash
# CI only: run inside a disposable Arch container; never run on a personal PC.
set -euo pipefail
[[ $EUID -eq 0 && -f /.dockerenv ]] || { echo 'Exige container descartavel'; exit 1; }
src=$(realpath "${1:?source directory}")
out=$(realpath "${2:?evidence directory}")
mkdir -p "$out/v1" "$out/v2" "$out/repo"
id builder >/dev/null 2>&1 || useradd -m builder
chown builder:builder "$out/v1" "$out/v2"
runuser -u builder -- bash "$src/ci/build-update-packages.sh" "$src" "$out/v1" 1
runuser -u builder -- bash "$src/ci/build-update-packages.sh" "$src" "$out/v2" 2
export GNUPGHOME
GNUPGHOME=$(mktemp -d); chmod 700 "$GNUPGHOME"
server_pid=
trap '[[ -z "$server_pid" ]] || kill "$server_pid" 2>/dev/null || true; rm -rf "$GNUPGHOME"' EXIT
# Throwaway CI key; do not distribute or trust it on user installations.
gpg --batch --pinentry-mode loopback --passphrase '' --quick-generate-key 'TitanOS CI ephemeral (TEST ONLY)' ed25519 sign 1d
fingerprint=$(gpg --batch --with-colons --list-secret-keys | awk -F: '$1=="fpr" {print $10; exit}')
gpg --batch --export "$fingerprint" > "$out/test-key.gpg"
printf '%s\n' "$fingerprint" > "$out/test-key-fingerprint.txt"
pacman-key --init
pacman-key --populate archlinux
pacman-key --add "$out/test-key.gpg"
pacman-key --lsign-key "$fingerprint"
repo="$out/repo"
publish_test() {
    local release=$1 pkg copied=()
    for pkg in "$out/$release"/*.pkg.tar.zst; do
        cp "$pkg" "$repo/"
        pkg="$repo/$(basename "$pkg")"
        gpg --batch --yes --local-user "$fingerprint" --detach-sign --output "$pkg.sig" "$pkg"
        copied+=("$pkg")
    done
    repo-add --sign --key "$fingerprint" "$repo/titanos-testing.db.tar.gz" "${copied[@]}"
    # Artifact archives need regular .db and .db.sig files, not dangling links.
    for name in titanos-testing.db titanos-testing.db.sig; do
        if [[ -L "$repo/$name" ]]; then cp -L "$repo/$name" "$repo/$name.tmp"; mv -Tf "$repo/$name.tmp" "$repo/$name"; fi
    done
}
publish_test v1
python -m http.server 8765 --bind 127.0.0.1 --directory "$repo" > "$out/http.log" 2>&1 &
server_pid=$!
for _ in {1..20}; do curl -fsS http://127.0.0.1:8765/titanos-testing.db >/dev/null && break; sleep 1; done
curl -fsS http://127.0.0.1:8765/titanos-testing.db.sig >/dev/null
cat >> /etc/pacman.conf <<'CONF'

[titanos-testing]
SigLevel = Required TrustedOnly
Server = http://127.0.0.1:8765
CONF
pacman -Syu --noconfirm titanos-branding titanos-wallpapers titanos-release titanos-update-center titanos-repo-config
pacman -Q titanos-branding titanos-wallpapers titanos-release titanos-update-center titanos-repo-config
test "$(pacman -Q titanos-release | awk '{print $2}')" = '0.4.0-1'
test -r /usr/share/wallpapers/TitanOS/horizonte.jpg
test -e /usr/share/wallpapers/TitanOSHorizonte/contents/images/1672x941.jpg
# All original and new wallpapers must be registered and their images readable.
for key in horizonte aurora crepusculo eclipse safira rubra esmeralda orbital cobre prisma opala prata; do
    test -r "/usr/share/wallpapers/TitanOS/$key.jpg"
    test -e "/usr/share/wallpapers/TitanOS${key^}/contents/images/1672x941.jpg"
    test -r "/usr/share/wallpapers/TitanOS${key^}/metadata.json"
done
# Create an ordinary user's file; it must survive the package upgrade.
runuser -u builder -- sh -c 'printf "%s\n" "arquivo pessoal" > "$HOME/titanos-user-file.txt"'
publish_test v2
runuser -u builder -- env LC_ALL=C checkupdates | tee "$out/updates-before.txt"
grep -F 'titanos-release 0.4.0-1 -> 0.4.0-2' "$out/updates-before.txt"
pacman -Syu --noconfirm
test "$(pacman -Q titanos-release | awk '{print $2}')" = '0.4.0-2'
python - <<'PY'
import json
assert json.load(open('/usr/share/titanos/release.json'))['pkgrel'] == 2
PY
runuser -u builder -- grep -Fx 'arquivo pessoal' /home/builder/titanos-user-file.txt
QT_QPA_PLATFORM=offscreen runuser -u builder -- env QT_QPA_PLATFORM=offscreen python - <<'PY'
import sys
sys.path.insert(0,"/usr/lib/titanos/updates")
from PyQt6.QtWidgets import QApplication
from central import Central
app=QApplication([])
w=Central(demo=True)
w.refresh()
assert w.table.rowCount()==2 and not w.install_btn.isEnabled()
print("Qt demo: 2 sample updates, privileged action disabled")
PY
runuser -u builder -- env QT_QPA_PLATFORM=offscreen TITANOS_SOURCE="$src" python - <<'PY_WALL'
import os, sys
sys.path.insert(0,os.environ["TITANOS_SOURCE"]+"/titanos/desktop")
from PyQt6.QtWidgets import QApplication
from inicio import BoasVindas, TEMAS
app=QApplication([])
w=BoasVindas()
w.show()
app.processEvents()
assert len(TEMAS) == len(w.buttons) == 12
assert all(not b.icon().isNull() for b in w.buttons.values())
assert w.width() <= 1024 and w.height() <= 700, (w.width(),w.height())
assert w.grab().save("/tmp/titanos-wallpapers.png")
print("KDE wallpaper selector: 12 themes, all icons loaded", w.width(), w.height())
PY_WALL
cp /tmp/titanos-wallpapers.png "$out/wallpaper-selector.png"
for key in horizonte aurora crepusculo eclipse safira rubra esmeralda orbital cobre prisma opala prata; do
    test -r "/usr/share/wallpapers/TitanOS/$key.jpg"
    test -e "/usr/share/wallpapers/TitanOS${key^}/contents/images/1672x941.jpg"
done
# A tampered package cannot pass signature verification.
pkg=$(find "$repo" -name 'titanos-release-0.4.0-2-*.pkg.tar.zst' -print -quit)
cp "$pkg" "$out/tampered.pkg"
printf X >> "$out/tampered.pkg"
if gpg --batch --verify "$pkg.sig" "$out/tampered.pkg"; then echo 'Unexpected valid signature' >&2; exit 1; fi
rm "$out/tampered.pkg"
pacman -Q titanos-branding titanos-wallpapers titanos-release titanos-update-center titanos-repo-config > "$out/pkg-versions.txt"
printf '%s\n' 'PASS: signed repository via HTTP, installation and complete upgrade 0.4.0-1 to 0.4.0-2 in container; personal file preserved; demo UI and signature tamper check.' > "$out/result.txt"
