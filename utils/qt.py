"""
Capa de compatibilidad Qt.

SuperInstall funciona con la librería Qt para Python que traiga la distribución:
PyQt6, PySide6 o PyQt5 (en ese orden de preferencia). Así no hace falta descargar
nada con pip y funciona también en procesadores antiguos: las versiones de Qt
empaquetadas por las distribuciones se compilan para cualquier x86-64, mientras
que las ruedas de pip recientes exigen SSE4.2.

Para forzar una librería concreta:  SUPERINSTALL_QT_API=PySide6 superinstall
"""
import importlib
import os

_PREFERENCIA = ("PyQt6", "PySide6", "PyQt5")


class QtNoDisponible(ImportError):
    """No hay ninguna librería Qt para Python instalada."""


def _cargar():
    forzada = os.environ.get("SUPERINSTALL_QT_API", "").strip()
    candidatas = ([forzada] if forzada else []) + [c for c in _PREFERENCIA if c != forzada]
    errores = []
    for api in candidatas:
        try:
            core = importlib.import_module(f"{api}.QtCore")
            gui = importlib.import_module(f"{api}.QtGui")
            widgets = importlib.import_module(f"{api}.QtWidgets")
            return api, core, gui, widgets
        except ImportError as e:
            errores.append(f"{api}: {e}")
    raise QtNoDisponible("No se encontró PyQt6, PySide6 ni PyQt5.\n" + "\n".join(errores))


QT_API, QtCore, QtGui, QtWidgets = _cargar()

# --- Nombres comunes, iguales en las tres librerías ---
Qt = QtCore.Qt
QObject = QtCore.QObject
QTimer = QtCore.QTimer
QSize = QtCore.QSize
Signal = getattr(QtCore, "Signal", None) or QtCore.pyqtSignal

QUrl = QtCore.QUrl

QPixmap = QtGui.QPixmap
QIcon = QtGui.QIcon
QDesktopServices = QtGui.QDesktopServices

QApplication = QtWidgets.QApplication
QMainWindow = QtWidgets.QMainWindow
QWidget = QtWidgets.QWidget
QFrame = QtWidgets.QFrame
QLabel = QtWidgets.QLabel
QPushButton = QtWidgets.QPushButton
QToolButton = QtWidgets.QToolButton
QLineEdit = QtWidgets.QLineEdit
QProgressBar = QtWidgets.QProgressBar
QScrollArea = QtWidgets.QScrollArea
QStackedWidget = QtWidgets.QStackedWidget
QVBoxLayout = QtWidgets.QVBoxLayout
QHBoxLayout = QtWidgets.QHBoxLayout
QFileDialog = QtWidgets.QFileDialog
QMessageBox = QtWidgets.QMessageBox


def adaptar_al_escritorio(app):
    """
    Usa el tema de iconos y la fuente del escritorio. Qt no los detecta solo en GNOME,
    Cinnamon, MATE o XFCE (en KDE Plasma sí, así que ahí no tocamos nada).
    """
    import shutil
    import subprocess

    # Adwaita trae iconos PNG: sirve de respaldo si falta el complemento SVG de Qt
    QIcon.setFallbackThemeName("Adwaita" if os.path.isdir("/usr/share/icons/Adwaita") else "hicolor")
    # Sin integración de escritorio, Qt solo busca en sus recursos (':/icons').
    # Añadimos las rutas estándar XDG, incluidas las de Flatpak.
    datos = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    carpetas = [os.path.expanduser("~/.local/share/icons"), os.path.expanduser("~/.icons")]
    carpetas += [os.path.join(d, "icons") for d in datos.split(":") if d]
    carpetas += ["/usr/local/share/icons", "/usr/share/icons", "/var/lib/flatpak/exports/share/icons",
                 os.path.expanduser("~/.local/share/flatpak/exports/share/icons")]
    rutas = list(QIcon.themeSearchPaths())
    for c in carpetas:
        if c not in rutas and os.path.isdir(c):
            rutas.append(c)
    QIcon.setThemeSearchPaths(rutas)

    if "kde" in os.environ.get("XDG_CURRENT_DESKTOP", "").lower() or not shutil.which("gsettings"):
        return

    def leer(esquema, clave):
        try:
            r = subprocess.run(["gsettings", "get", esquema, clave], capture_output=True, text=True, timeout=3)
            return r.stdout.strip().strip("'") if r.returncode == 0 else ""
        except Exception:
            return ""

    for esquema in ("org.gnome.desktop.interface", "org.cinnamon.desktop.interface", "org.mate.interface"):
        tema = leer(esquema, "icon-theme")
        if tema:
            if QIcon.themeName() in ("", "hicolor"):
                QIcon.setThemeName(tema)
            fuente = leer(esquema, "font-name")  # p. ej. "Inter Variable 10"
            familia, _, tam = fuente.rpartition(" ")
            if familia and tam.replace(".", "", 1).isdigit():
                app.setFont(QtGui.QFont(familia, round(float(tam))))
            break


def posicion_global(evento):
    """Posición global del ratón (QPoint) en Qt5 y Qt6."""
    if hasattr(evento, "globalPosition"):
        return evento.globalPosition().toPoint()
    return evento.globalPos()
