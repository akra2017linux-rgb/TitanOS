#!/usr/bin/env bash
# Executar somente no ambiente descartável de compilação Arch.
set -euo pipefail
dest=${1:?Informe uma pasta de saída absoluta}
[[ $dest = /* && $dest != / ]]
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
cd "$temp"
curl --retry 3 -fsSL https://deb.debian.org/debian/pool/main/c/calamares/calamares_3.4.3.orig.tar.xz -o calamares.tar.xz
echo 'b62832265be9e1b80ab4a0851f28cae28ef6808ae6c4969c5ac0369f748f0c29  calamares.tar.xz' | sha256sum -c -
mkdir src
tar -xJf calamares.tar.xz --strip-components=1 -C src
# Usar os cabeçalhos correspondentes ao Python do Arch.
mv src/3rdparty/pybind11/include/pybind11 pybind-vendor
ln -s /usr/include/pybind11 src/3rdparty/pybind11/include/pybind11
modules="welcome locale keyboard partition users summary mount unpackfs machineid localecfg fstab shellprocess initcpiocfg initcpio hwclock grubcfg bootloader umount finished luksbootkeyfile luksopenswaphookcfg"
skip=()
for path in src/src/modules/*/; do
    name=$(basename "$path")
    [[ " $modules " == *" $name "* ]] || skip+=("$name")
done
cmake -S src -B build -G Ninja -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_CXX_FLAGS_RELEASE="-O1 -DNDEBUG" -DCMAKE_INSTALL_PREFIX=/usr \
    -DCMAKE_INSTALL_LIBDIR=lib -DCMAKE_INSTALL_SYSCONFDIR=/etc \
    -DWITH_QT6=ON -DWITH_PYTHON=ON -DWITH_PYBIND11=ON -DINSTALL_CONFIG=ON \
    -DBUILD_TESTING=OFF -DSKIP_MODULES="${skip[*]}"
cmake --build build --parallel 4
DESTDIR="$dest" cmake --install build --strip
test -x "$dest/usr/bin/calamares"
for name in $modules; do
    test -f "$dest/usr/lib/calamares/modules/$name/module.desc" || { echo "Falta módulo $name"; exit 1; }
done
# O atalho da ISO é fornecido pelo TitanOS.
rm -f "$dest/usr/share/applications/calamares.desktop"
