#!/usr/bin/env bash
# Raiz do sistema de arquivos da ISO antes do pacstrap.
set -euo pipefail
root=${1:?Falta a raiz da imagem}
[[ $root = /* && $root != / ]]
share=$root/usr/share
etc=$root/etc
conf=$etc/xdg
lib=$root/usr/local/lib/titanos
tema=$share/plasma/look-and-feel/org.titanos.desktop
mkdir -p "$etc/X11/xorg.conf.d" "$conf/autostart" "$lib" "$share/applications" \
    "$share/wallpapers/TitanOS" "$tema/contents/"{layouts,splash} "$root/root/.config/autostart"
install -Dm644 titanos/arte/titanos.png "$share/pixmaps/titanos.png"
install -m644 titanos/arte/*.jpg "$share/wallpapers/TitanOS/"
install -m644 titanos/desktop/inicio.py "$lib/"
install -m644 titanos/boot/Splash.qml "$tema/contents/splash/"
install -m644 titanos/instalador/preparar-destino.sh "$lib/"

echo 'LANG=pt_BR.UTF-8' > "$etc/locale.conf"
echo 'KEYMAP=br-abnt2' > "$etc/vconsole.conf"
ln -sfn /usr/share/zoneinfo/America/Sao_Paulo "$etc/localtime"
echo titanos > "$etc/hostname"
echo 'TitanOS 0.3 • Sistema experimental em português do Brasil' > "$etc/motd"
cat > "$etc/X11/xorg.conf.d/00-keyboard.conf" <<'EOF'
Section "InputClass"
    Identifier "Teclado brasileiro"
    MatchIsKeyboard "on"
    Option "XkbLayout" "br"
    Option "XkbModel" "abnt2"
EndSection
EOF
cat > "$conf/kxkbrc" <<'EOF'
[Layout]
Use=true
LayoutList=br
Model=abnt2
EOF
cat > "$conf/plasma-localerc" <<'EOF'
[Formats]
LANG=pt_BR.UTF-8

[Translations]
LANGUAGE=pt_BR
EOF
cat > "$conf/kdeglobals" <<'EOF'
[KDE]
LookAndFeelPackage=org.titanos.desktop

[General]
ColorScheme=BreezeDark
AccentColor=58,214,198

[Locale]
Language=pt_BR
EOF
cat > "$conf/ksplashrc" <<'EOF'
[KSplash]
Engine=KSplashQML
Theme=org.titanos.desktop
EOF
cat > "$conf/kscreenlockerrc" <<'EOF'
[Greeter]
WallpaperPlugin=org.kde.image

[Greeter][Wallpaper][org.kde.image][General]
Image=file:///usr/share/wallpapers/TitanOS/aurora.jpg
EOF
cat > "$conf/plasma-welcomerc" <<'EOF'
[General]
LastSeenVersion=6.8.4
ShowUpdatePage=false
EOF
cat > "$conf/kded6rc" <<'EOF'
[Module-kded_plasma_welcome]
autoload=false
EOF
cat > "$tema/metadata.json" <<'EOF'
{"KPackageStructure":"Plasma/LookAndFeel","KPlugin":{"Id":"org.titanos.desktop","Name":"TitanOS","Version":"0.3","Description":"Horizonte glacial e detalhes em turquesa"}}
EOF
cat > "$tema/contents/defaults" <<'EOF'
[kdeglobals][KDE]
widgetStyle=Breeze
[kdeglobals][General]
ColorScheme=BreezeDark
[kdeglobals][Icons]
Theme=breeze-dark
[plasmarc][Theme]
name=default
[ksplashrc][KSplash]
Theme=org.titanos.desktop
[Wallpaper]
Image=TitanOSHorizonte
EOF
cat > "$tema/contents/layouts/org.kde.plasma.desktop-layout.js" <<'EOF'
loadTemplate("org.kde.plasma.desktop.defaultPanel");
for (const desktop of desktopsForActivity(currentActivity())) {
    desktop.wallpaperPlugin = "org.kde.image";
    desktop.currentConfigGroup = ["Wallpaper", "org.kde.image", "General"];
    desktop.writeConfig("Image", "file:///usr/share/wallpapers/TitanOS/horizonte.jpg");
}
for (const panel of panels()) {
    for (const widget of panel.widgets("org.kde.plasma.kickoff")) {
        widget.currentConfigGroup = ["General"];
        widget.writeConfig("icon", "titanos");
    }
}
EOF
# Os quatro fundos também aparecem na seleção nativa do Plasma.
for item in 'horizonte:Horizonte glacial' 'aurora:Aurora violeta' 'crepusculo:Crepúsculo dourado' 'eclipse:Eclipse anular' 'safira:Nebulosa safira' 'rubra:Aurora rubra' 'esmeralda:Oásis esmeralda' 'orbital:Cidade orbital' 'cobre:Dunas de cobre' 'prisma:Anel prismático' 'opala:Céu de opala' 'prata:Mar de prata'; do
    key=${item%%:*}
    dir="$share/wallpapers/TitanOS${key^}"
    mkdir -p "$dir/contents/images"
    printf '{"KPlugin":{"Name":"%s","Id":"TitanOS%s","Authors":[{"Name":"TitanOS"}]}}\n' \
        "${item#*:}" "${key^}" > "$dir/metadata.json"
    ln -s "../../../TitanOS/$key.jpg" "$dir/contents/images/1672x941.jpg"
done
cat > "$share/applications/titanos-inicio.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Boas-vindas ao TitanOS
Exec=/usr/bin/python /usr/local/lib/titanos/inicio.py
Icon=/usr/share/pixmaps/titanos.png
Categories=System;
Terminal=false
EOF
cp "$share/applications/titanos-inicio.desktop" "$root/root/.config/autostart/"
cat > "$share/applications/titanos-instalar.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Instalar TitanOS
Exec=/usr/bin/calamares
Icon=/usr/share/pixmaps/titanos.png
Categories=System;
Terminal=false
EOF
cat > "$etc/xdg/titanos-inicio.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Fundo inicial da sessão
Exec=/usr/bin/bash /usr/local/lib/titanos/fundo.sh
OnlyShowIn=KDE;
EOF
mv "$etc/xdg/titanos-inicio.desktop" "$root/root/.config/autostart/titanos-fundo.desktop"
cat > "$lib/fundo.sh" <<'EOF'
#!/usr/bin/env bash
for ((i=0; i<20; i++)); do
    if busctl --user --auto-start=no --timeout=2s call org.kde.plasmashell /PlasmaShell org.freedesktop.DBus.Peer Ping 2>/dev/null; then
        plasma-apply-wallpaperimage /usr/share/wallpapers/TitanOS/horizonte.jpg && exit 0
    fi
    sleep 1
done
exit 1
EOF
# O Archiso executa esta etapa depois de instalar os pacotes e antes de compactar a ISO.
cat > "$root/root/customize_airootfs.sh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
sed -i 's/^#\s*pt_BR.UTF-8 UTF-8/pt_BR.UTF-8 UTF-8/' /etc/locale.gen
grep -q '^pt_BR.UTF-8 UTF-8' /etc/locale.gen || echo 'pt_BR.UTF-8 UTF-8' >> /etc/locale.gen
locale-gen
locale -a | grep -ix 'pt_BR.utf8'
rm -f /etc/os-release
cat > /etc/os-release <<'OS'
NAME=TitanOS
PRETTY_NAME="TitanOS 0.3 Experimental"
ID=titanos
ID_LIKE=arch
VERSION_ID=0.3
LOGO=titanos
HOME_URL="https://github.com/akra2017linux-rgb/TitanOS"
OS
install -Dm644 /usr/share/pixmaps/titanos.png /usr/share/icons/hicolor/512x512/apps/titanos.png
# O módulo de apresentação padrão concorre com as boas-vindas personalizadas.
rm -f /usr/lib/qt6/plugins/kf6/kded/kded_plasma_welcome.so
test -x /usr/bin/calamares
test -x /usr/bin/plasma-apply-wallpaperimage
test -r /usr/share/wallpapers/TitanOSHorizonte/contents/images/1672x941.jpg
python -c 'from PyQt6.QtWidgets import QApplication'
ldconfig
EOF
