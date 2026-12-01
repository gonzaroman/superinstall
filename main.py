import os
import shutil
import subprocess
import sys

# Comandos para instalar la librería Qt de Python en cada familia de distribuciones
_INSTALAR_QT = {
    "apt-get": "sudo apt install python3-pyqt6   (o python3-pyqt5)",
    "dnf": "sudo dnf install python3-pyqt6",
    "zypper": "sudo zypper install python3-PyQt6",
    "pacman": "sudo pacman -S python-pyqt6",
}


def _avisar_falta_qt(detalle):
    gestor = next((g for g in _INSTALAR_QT if shutil.which(g)), None)
    comando = _INSTALAR_QT.get(gestor, "Instala PyQt6, PySide6 o PyQt5 para Python 3")
    mensaje = ("SuperInstall necesita la librería Qt para Python.\n\n"
               f"Instálala con:\n{comando}")
    print(f"{mensaje}\n\n{detalle}", file=sys.stderr)
    # Mostrarlo también en una ventana si se lanzó desde el menú (sin terminal)
    for herramienta, args in (("zenity", ["--error", "--title=SuperInstall", f"--text={mensaje}"]),
                              ("kdialog", ["--title", "SuperInstall", "--error", mensaje])):
        if shutil.which(herramienta):
            subprocess.run([herramienta, *args])
            break


def main():
    """Punto de entrada principal de la aplicación."""
    # Algunos temas de iconos traen SVG con detalles que Qt no entiende; no es un error real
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
    # Asocia la ventana con superinstall.desktop (icono correcto en Wayland)
    app.setDesktopFileName("superinstall")
    adaptar_al_escritorio(app)
    if os.environ.get("SUPERINSTALL_DEBUG"):
        print(f"SuperInstall usando {QT_API}")

    window = InstaladorPro()
    window.show()

    # "Abrir con SuperInstall" o doble clic: el archivo llega como argumento
    archivos = [a for a in sys.argv[1:] if not a.startswith("-") and os.path.isfile(a)]
    if archivos:
        window.preparar_archivo(os.path.abspath(archivos[0]))

    _modo_captura(app, window)
    sys.exit(app.exec())


def _modo_captura(app, window):
    """
    Herramienta de desarrollo: guarda una imagen de la ventana y cierra la app.
      SUPERINSTALL_CAPTURA=/tmp/v.png   archivo de salida (activa el modo)
      SUPERINSTALL_VISTA=gestionar      vista a mostrar (instalar por defecto)
      SUPERINSTALL_ARCHIVO=app.deb      archivo a cargar en la vista instalar
    Combínalo con QT_QPA_PLATFORM=offscreen para no mostrar nada en pantalla.
    """
    salida = os.environ.get("SUPERINSTALL_CAPTURA")
    if not salida:
        return
    from utils.qt import QTimer
    if os.environ.get("SUPERINSTALL_VISTA") == "gestionar":
        QTimer.singleShot(200, lambda: window.cambiar_vista(1))
    archivo = os.environ.get("SUPERINSTALL_ARCHIVO")
    if archivo:
        QTimer.singleShot(200, lambda: window.preparar_archivo(os.path.abspath(archivo)))
    espera = int(os.environ.get("SUPERINSTALL_ESPERA", "2500"))
    QTimer.singleShot(espera, lambda: (window.grab().save(salida), app.quit()))


if __name__ == "__main__":
    main()
