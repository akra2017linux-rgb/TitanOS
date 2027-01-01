#!/usr/bin/env bash
# Build experimental packages from a checked-out TitanOS source, as a non-root user.
set -euo pipefail
[[ $EUID -ne 0 ]] || { echo 'Execute makepkg como usuário comum.' >&2; exit 1; }
source_dir=$(realpath "${1:?source directory}")
destination=$(realpath "${2:?output directory}")
pkgrel=${3:-1}
[[ $pkgrel =~ ^[1-9][0-9]*$ ]]
version=0.4.0
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$destination" "$work/generated"
# Existing script generates assets in a disposable root. Do not execute live
# root customizations or copy boot/install configuration into these packages.
(cd "$source_dir"; bash titanos/desktop/configurar.sh "$work/generated")
build() {
    local pkgname=$1 description=$2 depends=$3
    local pkgdir="$work/$pkgname" digest
    mkdir -p "$pkgdir/payload"
    case "$pkgname" in
        titanos-branding)
            mkdir -p "$pkgdir/payload/usr/share/plasma/look-and-feel" "$pkgdir/payload/usr/share/pixmaps"
            cp -a "$work/generated/usr/share/plasma/look-and-feel/org.titanos.desktop" "$pkgdir/payload/usr/share/plasma/look-and-feel/"
            sed -i 's/"Version":"0.3"/"Version":"0.4"/' "$pkgdir/payload/usr/share/plasma/look-and-feel/org.titanos.desktop/metadata.json"
            cp "$work/generated/usr/share/pixmaps/titanos.png" "$pkgdir/payload/usr/share/pixmaps/"
            ;;
        titanos-wallpapers)
            mkdir -p "$pkgdir/payload/usr/share/wallpapers"
            cp -a "$work/generated/usr/share/wallpapers/"TitanOS* "$pkgdir/payload/usr/share/wallpapers/"
            ;;
        titanos-release)
            mkdir -p "$pkgdir/payload/usr/share/titanos"
            printf '{"name":"TitanOS","version":"%s","pkgrel":%s,"channel":"testing"}\n' "$version" "$pkgrel" > "$pkgdir/payload/usr/share/titanos/release.json"
            ;;
        titanos-update-center)
            install -Dm644 "$source_dir/titanos/updates/central.py" "$pkgdir/payload/usr/lib/titanos/updates/central.py"
            install -Dm644 "$source_dir/titanos/updates/update_core.py" "$pkgdir/payload/usr/lib/titanos/updates/update_core.py"
            install -Dm644 "$source_dir/titanos/updates/titanos-updates.desktop" "$pkgdir/payload/usr/share/applications/titanos-updates.desktop"
            ;;
        titanos-repo-config)
            install -Dm644 "$source_dir/titanos/updates/pacman.conf.example" "$pkgdir/payload/usr/share/titanos/pacman.conf.example"
            ;;
        *) exit 1;;
    esac
    mkdir -p "$pkgdir/payload/usr/share/licenses/$pkgname"
    printf '%s\n' 'Experimental TitanOS integration; source and asset license review pending before stable distribution.' > "$pkgdir/payload/usr/share/licenses/$pkgname/NOTICE"
    (
        cd "$pkgdir"
        tar --sort=name --mtime='@0' --owner=0 --group=0 --numeric-owner -cf payload.tar payload
        digest=$(sha256sum payload.tar | cut -d' ' -f1)
        cat > PKGBUILD <<PKG
pkgname=$pkgname
pkgver=$version
pkgrel=$pkgrel
pkgdesc='$description'
arch=('any')
url='https://github.com/akra2017linux-rgb/TitanOS'
license=('custom')
depends=($depends)
source=('payload.tar')
sha256sums=('$digest')
options=('!strip' '!debug')
package() {
    cp -a "\$srcdir/payload/." "\$pkgdir/"
}
PKG
        makepkg --nodeps --noconfirm --cleanbuild
        cp -- ./*.pkg.tar.zst "$destination/"
    )
}
build titanos-wallpapers 'Papeis de parede TitanOS' ''
build titanos-branding 'Identidade visual TitanOS' "'titanos-wallpapers'"
build titanos-release 'Metadados da versao TitanOS' ''
build titanos-update-center 'Central de atualizacoes TitanOS' "'python-pyqt6' 'pacman-contrib' 'konsole' 'sudo' 'titanos-release'"
build titanos-repo-config 'Exemplo desativado do repositorio TitanOS' ''
