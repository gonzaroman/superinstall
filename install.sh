#!/bin/sh
# Instalador universal de SuperInstall (cualquier distribución Linux).
#
#   ./install.sh               instala (pide la contraseña de administrador)
#   ./install.sh --uninstall   desinstala
#
# En Debian/Ubuntu/Mint/Zorin también puedes usar el paquete .deb de Releases.
set -eu

RAIZ=$(cd "$(dirname "$0")" && pwd)
PREFIJO=/usr/local
APP_DIR="$PREFIJO/share/superinstall"

if [ "$(id -u)" -eq 0 ]; then SUDO=""; else SUDO="sudo"; fi

info()  { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
aviso() { printf '\033[1;33m!!\033[0m %s\n' "$*"; }
error() { printf '\033[1;31mError:\033[0m %s\n' "$*" >&2; exit 1; }

desinstalar() {
    info "Desinstalando SuperInstall de $PREFIJO…"
    $SUDO rm -rf "$APP_DIR"
    $SUDO rm -f "$PREFIJO/bin/superinstall" \
                "$PREFIJO/share/applications/superinstall.desktop" \
                "$PREFIJO/share/icons/hicolor/256x256/apps/superinstall.png"
    command -v update-desktop-database >/dev/null 2>&1 && $SUDO update-desktop-database -q "$PREFIJO/share/applications" 2>/dev/null || true
    info "Listo."
}

hay_qt() {
    python3 - <<'EOF' 2>/dev/null
import importlib, sys
for api in ("PyQt6", "PySide6", "PyQt5"):
    try:
        importlib.import_module(api + ".QtWidgets"); sys.exit(0)
    except ImportError:
        pass
sys.exit(1)
EOF
}

instalar_dependencias() {
    if hay_qt && command -v pkexec >/dev/null 2>&1; then
        info "Dependencias ya presentes (Python, Qt y pkexec)."
        return
    fi
    info "Instalando dependencias con el gestor de paquetes del sistema…"
    if command -v apt-get >/dev/null 2>&1; then
        $SUDO apt-get update
        if $SUDO apt-get install -y python3 python3-pyqt6; then
            # Iconos SVG (la mayoría de temas de iconos los usan)
            $SUDO apt-get install -y qt6-svg-plugins 2>/dev/null || $SUDO apt-get install -y libqt6svg6 || true
        else
            $SUDO apt-get install -y python3 python3-pyqt5 libqt5svg5
        fi
        $SUDO apt-get install -y pkexec 2>/dev/null || $SUDO apt-get install -y policykit-1
    elif command -v dnf >/dev/null 2>&1; then
        $SUDO dnf install -y python3 python3-pyqt6 qt6-qtsvg polkit
    elif command -v zypper >/dev/null 2>&1; then
        $SUDO zypper --non-interactive install python3 python3-PyQt6 polkit
        $SUDO zypper --non-interactive install libQt6Svg6 || true
    elif command -v pacman >/dev/null 2>&1; then
        $SUDO pacman -S --noconfirm --needed python python-pyqt6 qt6-svg polkit
    else
        aviso "No reconozco tu gestor de paquetes. Instala a mano: python3, PyQt6 (o PySide6/PyQt5) y polkit."
    fi
    hay_qt || error "No se pudo instalar la librería Qt para Python (PyQt6, PySide6 o PyQt5)."
}

instalar() {
    [ -f "$RAIZ/main.py" ] || error "Ejecuta este script desde la carpeta del código de SuperInstall."
    if command -v dpkg-query >/dev/null 2>&1 && dpkg-query -W -f '${Status}' superinstall 2>/dev/null | grep -q " installed"; then
        aviso "Ya tienes SuperInstall instalado como paquete .deb. Actualízalo con el .deb nuevo en vez de este script."
        exit 1
    fi

    instalar_dependencias

    info "Copiando SuperInstall a $APP_DIR…"
    $SUDO rm -rf "$APP_DIR"
    $SUDO mkdir -p "$APP_DIR"
    for item in main.py VERSION core gui utils assets; do
        $SUDO cp -r "$RAIZ/$item" "$APP_DIR/"
    done
    $SUDO find "$APP_DIR" -name __pycache__ -type d -prune -exec rm -rf {} +
    $SUDO chmod -R u=rwX,go=rX "$APP_DIR"

    $SUDO install -Dm755 "$RAIZ/packaging/superinstall"         "$PREFIJO/bin/superinstall"
    $SUDO install -Dm644 "$RAIZ/packaging/superinstall.desktop" "$PREFIJO/share/applications/superinstall.desktop"
    $SUDO install -Dm644 "$RAIZ/packaging/superinstall.png"     "$PREFIJO/share/icons/hicolor/256x256/apps/superinstall.png"

    command -v update-desktop-database >/dev/null 2>&1 && $SUDO update-desktop-database -q "$PREFIJO/share/applications" 2>/dev/null || true
    command -v gtk-update-icon-cache >/dev/null 2>&1 && $SUDO gtk-update-icon-cache -q -t "$PREFIJO/share/icons/hicolor" 2>/dev/null || true

    info "SuperInstall instalado. Ábrelo desde el menú o ejecuta: superinstall"
}

case "${1:-}" in
    --uninstall|-u) desinstalar ;;
    ""|--install)   instalar ;;
    *) echo "Uso: $0 [--uninstall]"; exit 2 ;;
esac
