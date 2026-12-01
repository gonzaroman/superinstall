import os
import shutil
import subprocess
import sys

_INSTALAR_QT = {
    "apt-get": "sudo apt install python3-pyqt6   (or python3-pyqt5)",
    "dnf": "sudo dnf install python3-pyqt6",
    "zypper": "sudo zypper install python3-PyQt6",
    "pacman": "sudo pacman -S python-pyqt6",
}


def _avisar_falta_qt(detalle):
    gestor = next((g for g in _INSTALAR_QT if shutil.which(g)), None)
    comando = _INSTALAR_QT.get(gestor, "Install PyQt6, PySide6 or PyQt5 for Python 3")
    from utils.helpers import cargar_traducciones
    texto = cargar_traducciones().get("qt_missing", "SuperInstall needs the Qt library for Python.\n\nInstall it with:")
    mensaje = f"{texto}\n{comando}"
    print(f"{mensaje}\n\n{detalle}", file=sys.stderr)
    for herramienta, args in (("zenity", ["--error", "--title=SuperInstall", f"--text={mensaje}"]),
                              ("kdialog", ["--title", "SuperInstall", "--error", mensaje])):
        if shutil.which(herramienta):
            subprocess.run([herramienta, *args])
            break


def main():
    # Some icon themes contain SVG features Qt warns about; harmless.
    os.environ.setdefault("QT_LOGGING_RULES", "qt.svg.warning=false")
    try:
        from utils.qt import QApplication, QT_API, adaptar_al_escritorio
    except ImportError as e:
        _avisar_falta_qt(e)
        sys.exit(1)

    from gui.main_window import InstaladorPro

    app = QApplication(sys.argv)
    app.setApplicationName("SuperInstall")
    app.setOrganizationName("GonzaRoman")
    app.setDesktopFileName("superinstall")
    adaptar_al_escritorio(app)
    if os.environ.get("SUPERINSTALL_DEBUG"):
        print(f"SuperInstall using {QT_API}")

    window = InstaladorPro()
    window.show()

    archivos = [a for a in sys.argv[1:] if not a.startswith("-") and os.path.isfile(a)]
    if archivos:
        window.preparar_archivo(os.path.abspath(archivos[0]))

    _modo_captura(app, window)
    sys.exit(app.exec())


def _modo_captura(app, window):
    # Dev tool: saves a picture of the window and quits. See "Screenshot mode" in README.md.
    salida = os.environ.get("SUPERINSTALL_SCREENSHOT")
    if not salida:
        return
    from utils.qt import QTimer
    if os.environ.get("SUPERINSTALL_VIEW") == "manage":
        QTimer.singleShot(200, lambda: window.cambiar_vista(1))
    archivo = os.environ.get("SUPERINSTALL_FILE")
    if archivo:
        QTimer.singleShot(200, lambda: window.preparar_archivo(os.path.abspath(archivo)))
    espera = int(os.environ.get("SUPERINSTALL_DELAY", "2500"))
    QTimer.singleShot(espera, lambda: (window.grab().save(salida), app.quit()))


if __name__ == "__main__":
    main()
