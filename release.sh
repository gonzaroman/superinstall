#!/bin/sh
# Publica una nueva versión de SuperInstall en GitHub Releases.
# Las instalaciones existentes (1.1.0 o superior) verán el aviso de actualización al abrir la app.
#
# Pasos previos:
#   1. Sube el número en el archivo VERSION (p. ej. 1.1.0 -> 1.2.0) y haz commit y push.
#   2. Construye el paquete en Debian/Ubuntu/Zorin:  ./build-deb.sh
#   3. Ejecuta:  ./release.sh  [notas.md]      (sin notas, GitHub las genera con los commits)
#
# Necesita la herramienta gh con sesión iniciada (gh auth login).
set -eu

cd "$(dirname "$0")"
VERSION=$(tr -d ' \n' < VERSION)
ETIQUETA="v$VERSION"
DEB="dist/superinstall_${VERSION}_all.deb"

command -v gh >/dev/null || { echo "Falta gh (GitHub CLI): https://cli.github.com"; exit 1; }
[ -f "$DEB" ] || { echo "No existe $DEB. Constrúyelo antes con ./build-deb.sh"; exit 1; }
if ! git diff --quiet || ! git diff --cached --quiet; then
    echo "Hay cambios sin commit. Haz commit y push antes de publicar."; exit 1
fi
if gh release view "$ETIQUETA" >/dev/null 2>&1; then
    echo "La versión $ETIQUETA ya está publicada. Sube el número en VERSION."; exit 1
fi

ULTIMA=$(gh release view --json tagName -q .tagName 2>/dev/null || echo "ninguna")
echo "Última publicada: $ULTIMA  ->  nueva: $ETIQUETA"
printf "¿Publicar %s? [s/N] " "$ETIQUETA"
read -r RESPUESTA
[ "$RESPUESTA" = "s" ] || [ "$RESPUESTA" = "S" ] || { echo "Cancelado."; exit 1; }

if [ $# -ge 1 ] && [ -f "$1" ]; then
    gh release create "$ETIQUETA" "$DEB" --title "SuperInstall $ETIQUETA" --notes-file "$1" --target "$(git rev-parse HEAD)"
else
    gh release create "$ETIQUETA" "$DEB" --title "SuperInstall $ETIQUETA" --generate-notes --target "$(git rev-parse HEAD)"
fi
echo "Publicada. Los usuarios con SuperInstall 1.1.0 o superior verán el aviso al abrir la app."
