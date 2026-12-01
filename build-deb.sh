#!/bin/sh
# Construye dist/superinstall_<versión>_all.deb a partir del código.
# Uso (en Debian/Ubuntu/Mint/Zorin, necesita dpkg-deb):  ./build-deb.sh
set -eu

RAIZ=$(cd "$(dirname "$0")" && pwd)
VERSION=$(tr -d ' \n' < "$RAIZ/VERSION")
TMP=$(mktemp -d)
PKG="$TMP/superinstall"
trap 'rm -rf "$TMP"' EXIT

command -v dpkg-deb >/dev/null || { echo "Falta dpkg-deb: ejecútalo en Debian/Ubuntu."; exit 1; }

# 1. Código de la aplicación
mkdir -p "$PKG/usr/share/superinstall"
for item in main.py VERSION core gui utils assets; do
    cp -r "$RAIZ/$item" "$PKG/usr/share/superinstall/"
done
find "$PKG" -name __pycache__ -type d -prune -exec rm -rf {} +
find "$PKG" -name '*.pyc' -delete

# 2. Lanzador, acceso del menú e icono
install -Dm755 "$RAIZ/packaging/superinstall"         "$PKG/usr/bin/superinstall"
install -Dm644 "$RAIZ/packaging/superinstall.desktop" "$PKG/usr/share/applications/superinstall.desktop"
install -Dm644 "$RAIZ/packaging/superinstall.png"     "$PKG/usr/share/icons/hicolor/256x256/apps/superinstall.png"

# 3. Metadatos de Debian
mkdir -p "$PKG/DEBIAN"
TAM=$(du -sk "$PKG/usr" | cut -f1)
sed -e "s/@VERSION@/$VERSION/" -e "s/@SIZE@/$TAM/" "$RAIZ/packaging/debian/control" > "$PKG/DEBIAN/control"
install -m755 "$RAIZ/packaging/debian/postinst" "$PKG/DEBIAN/postinst"
install -m755 "$RAIZ/packaging/debian/postrm"   "$PKG/DEBIAN/postrm"

# 4. Permisos normales y paquete con propietario root
chmod 755 "$PKG"
find "$PKG/usr" -type d -exec chmod 755 {} +
find "$PKG/usr/share/superinstall" -type f -exec chmod 644 {} +
mkdir -p "$RAIZ/dist"
SALIDA="$RAIZ/dist/superinstall_${VERSION}_all.deb"
dpkg-deb --root-owner-group --build "$PKG" "$SALIDA"
echo "Creado: $SALIDA"
