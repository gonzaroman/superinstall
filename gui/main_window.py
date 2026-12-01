import os
import threading
import subprocess

from utils.qt import (QMainWindow, QVBoxLayout, QWidget, QFrame, QLabel, QPushButton, QFileDialog,
                      QHBoxLayout, QMessageBox, QProgressBar, QScrollArea, QLineEdit,
                      QStackedWidget, QToolButton, Qt, QTimer, QSize, QPixmap, QIcon, QObject,
                      Signal, posicion_global, QDesktopServices, QUrl)

from utils.system_check import SystemChecker
from utils.signals import Comunicador
from gui.widgets import WidgetAppInstalada
from core.managers.deb import DebManager
from core.managers.rpm import RpmManager
from core.managers.appimage import AppImageManager
from core.managers.flatpak import FlatpakManager
from core.managers.snap import SnapManager
from utils.helpers import cargar_traducciones, leer_version
from core import registro, actualizador

# Ruta base absoluta del archivo actual
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Formatos admitidos: extensión -> nombre del motor
FORMATOS = {
    ".deb": "deb",
    ".rpm": "rpm",
    ".appimage": "appimage",
    ".flatpakref": "flatpak",
    ".flatpak": "flatpak",
    ".snap": "snap",
}


def get_asset_path(relative_path):
    """Ruta absoluta a un recurso (funciona en desarrollo y una vez instalado)."""
    return os.path.normpath(os.path.join(BASE_DIR, "..", relative_path))


class _AvisosGestor(QObject):
    """Resultado de una desinstalación hecha en segundo plano: (éxito, clave_motivo, afectados)."""
    desinstalacion_terminada = Signal(bool, str, str)


class _AvisosActualizacion(QObject):
    """Avisos del actualizador, que trabaja en hilos."""
    encontrada = Signal(object)      # dict con los datos de la nueva versión
    sin_novedades = Signal(str)      # 'al_dia' o 'error' (solo en la comprobación manual)
    progreso = Signal(int)           # % de descarga
    instalando = Signal()
    terminada = Signal(bool, str)    # (éxito, mensaje de error)


class InstaladorPro(QMainWindow):
    def __init__(self):
        super().__init__()

        # 1. VENTANA "PREMIUM" (sin bordes, fondo translúcido)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.click_pos = None

        # 2. IDIOMA Y DATOS
        self.lang = cargar_traducciones()
        self.setWindowTitle(self.lang.get("window_title", "SuperInstall"))
        self.resize(950, 650)
        self.setMinimumSize(850, 550)
        self.setAcceptDrops(True)
        self.instalando = False
        self.modo_boton = "instalar"  # "instalar" o "activar"
        self.motor_pendiente = ""

        # 3. MANAGERS
        self.comunicador = Comunicador()
        self.managers = {
            "deb": DebManager(self.comunicador, self.lang),
            "rpm": RpmManager(self.comunicador, self.lang),
            "appimage": AppImageManager(self.comunicador, self.lang),
            "flatpak": FlatpakManager(self.comunicador, self.lang),
            "snap": SnapManager(self.comunicador, self.lang),
        }
        self.avisos_gestor = _AvisosGestor()

        # 4. SEÑALES (los managers trabajan en hilos; Qt entrega estas señales en el hilo de la UI)
        self.comunicador.icono_listo.connect(self.actualizar_icono_visual)
        self.comunicador.progreso_actualizado.connect(self.actualizar_progreso)
        self.comunicador.instalacion_completada.connect(self.mostrar_resultado)
        self.comunicador.soporte_activado.connect(self.soporte_activado)
        self.avisos_gestor.desinstalacion_terminada.connect(self.resultado_desinstalacion)

        self.avisos_act = _AvisosActualizacion()
        self.avisos_act.encontrada.connect(self.mostrar_actualizacion)
        self.avisos_act.sin_novedades.connect(self.resultado_busqueda_manual)
        self.avisos_act.progreso.connect(self.progreso_actualizacion)
        self.avisos_act.instalando.connect(self.instalando_actualizacion)
        self.avisos_act.terminada.connect(self.actualizacion_terminada)
        self.info_actualizacion = None
        self.desinstalando = False
        self.fila_eliminando = None

        # 5. UI
        self.setup_ui_base()
        self.cargar_estilos()

        # 6. ¿Hay una versión nueva en GitHub? (en segundo plano: no retrasa el arranque)
        threading.Thread(target=self.comprobar_actualizacion, daemon=True).start()

        self.ruta_archivo = ""
        self.manager_actual = None

    # ------------------------------------------------------------------ UI base

    def setup_ui_base(self):
        """Estructura: [Barra de título] -> [Cuerpo (barra lateral + contenido)]"""
        self.central_widget = QWidget()
        self.central_widget.setObjectName("central_widget")
        self.setCentralWidget(self.central_widget)

        self.layout_raiz = QVBoxLayout(self.central_widget)
        self.layout_raiz.setContentsMargins(0, 0, 0, 0)
        self.layout_raiz.setSpacing(0)

        # --- 1. BARRA DE TÍTULO PROPIA ---
        self.barra_titulo = QWidget()
        self.barra_titulo.setObjectName("barra_titulo")
        self.barra_titulo.setFixedHeight(44)
        ly_title = QHBoxLayout(self.barra_titulo)
        ly_title.setContentsMargins(16, 0, 10, 0)
        ly_title.setSpacing(8)

        self.lbl_app_icon = QLabel()
        self.lbl_app_icon.setPixmap(QIcon(get_asset_path("assets/icons/app.png")).pixmap(QSize(20, 20)))
        self.lbl_title_text = QLabel(self.lang.get("window_title", "SuperInstall"))
        self.lbl_title_text.setObjectName("titulo_ventana")
        ly_title.addWidget(self.lbl_app_icon)
        ly_title.addWidget(self.lbl_title_text)
        ly_title.addStretch()

        self.btn_min = QPushButton("–")
        self.btn_min.setObjectName("btn_control")
        self.btn_min.setFixedSize(28, 28)
        self.btn_min.clicked.connect(self.showMinimized)
        self.btn_close = QPushButton("✕")
        self.btn_close.setObjectName("btn_control_close")
        self.btn_close.setFixedSize(28, 28)
        self.btn_close.clicked.connect(self.close)
        ly_title.addWidget(self.btn_min)
        ly_title.addWidget(self.btn_close)
        self.layout_raiz.addWidget(self.barra_titulo)

        # --- 1b. FRANJA DE ACTUALIZACIÓN (oculta hasta que haya una versión nueva) ---
        self.barra_act = QFrame()
        self.barra_act.setObjectName("barra_actualizacion")
        ly_act = QHBoxLayout(self.barra_act)
        ly_act.setContentsMargins(18, 8, 12, 8)
        ly_act.setSpacing(10)
        self.lbl_act = QLabel("")
        self.lbl_act.setObjectName("lbl_actualizacion")
        ly_act.addWidget(self.lbl_act, 1)
        self.btn_act_notas = QPushButton(self.lang.get("btn_whats_new", "What's new"))
        self.btn_act_notas.setObjectName("btn_act_secundario")
        self.btn_act_notas.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_act_notas.clicked.connect(self.abrir_novedades)
        self.btn_act = QPushButton(self.lang.get("btn_update", "Update"))
        self.btn_act.setObjectName("btn_act_primario")
        self.btn_act.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_act.clicked.connect(self.pulsar_actualizar)
        self.btn_act_cerrar = QPushButton("✕")
        self.btn_act_cerrar.setObjectName("btn_act_cerrar")
        self.btn_act_cerrar.setFixedSize(26, 26)
        self.btn_act_cerrar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_act_cerrar.clicked.connect(self.barra_act.hide)
        for b in (self.btn_act_notas, self.btn_act):
            b.setFixedHeight(28)
        ly_act.addWidget(self.btn_act_notas)
        ly_act.addWidget(self.btn_act)
        ly_act.addWidget(self.btn_act_cerrar)
        self.barra_act.hide()
        self.layout_raiz.addWidget(self.barra_act)

        # --- 2. CUERPO ---
        self.contenedor_cuerpo = QWidget()
        self.layout_principal = QHBoxLayout(self.contenedor_cuerpo)
        self.layout_principal.setContentsMargins(0, 0, 0, 0)
        self.layout_principal.setSpacing(0)

        # Barra lateral
        self.sidebar = QWidget()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setFixedWidth(210)
        ly_sidebar = QVBoxLayout(self.sidebar)
        ly_sidebar.setContentsMargins(12, 18, 12, 14)
        ly_sidebar.setSpacing(4)

        self.btn_nav_instalar = self._boton_nav(self.lang.get("btn_install_nav", "Instalar"),
                                                "assets/icons/nav_install.png", 0)
        self.btn_nav_gestionar = self._boton_nav(self.lang.get("btn_manage_nav", "Gestionar"),
                                                 "assets/icons/nav_manage.png", 1)
        self.btn_nav_instalar.setChecked(True)
        ly_sidebar.addWidget(self.btn_nav_instalar)
        ly_sidebar.addWidget(self.btn_nav_gestionar)
        ly_sidebar.addStretch()

        lbl_version = QLabel(f"SuperInstall {leer_version()}")
        lbl_version.setObjectName("lbl_version_app")
        ly_sidebar.addWidget(lbl_version)
        self.btn_buscar_act = QPushButton(self.lang.get("btn_check_updates", "Check for updates"))
        self.btn_buscar_act.setObjectName("btn_buscar_act")
        self.btn_buscar_act.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_buscar_act.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_buscar_act.clicked.connect(self.buscar_actualizacion_manual)
        ly_sidebar.addWidget(self.btn_buscar_act, alignment=Qt.AlignmentFlag.AlignLeft)

        # Contenido
        self.stack = QStackedWidget()
        self.stack.setObjectName("contenido")
        self.vista_instalacion = QWidget()
        self.setup_view_instalar()
        self.vista_gestor = QWidget()
        self.setup_view_gestionar()
        self.stack.addWidget(self.vista_instalacion)
        self.stack.addWidget(self.vista_gestor)

        self.layout_principal.addWidget(self.sidebar)
        self.layout_principal.addWidget(self.stack)
        self.layout_raiz.addWidget(self.contenedor_cuerpo)

    def _boton_nav(self, texto, icono, indice):
        btn = QPushButton(f"  {texto}")
        btn.setObjectName("nav_item")
        btn.setCheckable(True)
        btn.setAutoExclusive(True)
        btn.setIcon(QIcon(get_asset_path(icono)))
        btn.setIconSize(QSize(22, 22))
        btn.setFixedHeight(42)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(lambda: self.cambiar_vista(indice))
        return btn

    # --- MOVER LA VENTANA (Wayland y X11) ---
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            pos_global = posicion_global(event)
            if self.barra_titulo.rect().contains(self.barra_titulo.mapFromGlobal(pos_global)):
                # Movimiento nativo del sistema: lo único que funciona en Wayland
                if self.windowHandle() and self.windowHandle().startSystemMove():
                    event.accept()
                    return
                self.click_pos = pos_global - self.frameGeometry().topLeft()
                event.accept()

    def mouseMoveEvent(self, event):
        if self.click_pos is not None:
            self.move(posicion_global(event) - self.click_pos)
            event.accept()

    def mouseReleaseEvent(self, event):
        self.click_pos = None

    def setup_view_instalar(self):
        """Vista principal: tarjeta para soltar el archivo e instalar"""
        exterior = QVBoxLayout(self.vista_instalacion)
        exterior.setContentsMargins(36, 30, 36, 36)
        exterior.addStretch()

        # La tarjeta entera es la zona para soltar archivos
        self.contenedor_icono = QFrame()
        self.contenedor_icono.setObjectName("zona_drop")
        self.contenedor_icono.setFixedWidth(500)
        self.contenedor_icono.setMinimumHeight(360)
        tarjeta = QVBoxLayout(self.contenedor_icono)
        tarjeta.setContentsMargins(36, 34, 36, 30)
        tarjeta.setSpacing(10)
        tarjeta.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.label_icono = QLabel()
        self.label_icono.setObjectName("label_logo_principal")
        self.label_icono.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label_icono.setFixedHeight(120)
        tarjeta.addWidget(self.label_icono)

        self.label_nombre = QLabel()
        self.label_nombre.setObjectName("label_nombre")
        self.label_nombre.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label_nombre.setWordWrap(True)
        tarjeta.addWidget(self.label_nombre)

        self.label_version = QLabel()
        self.label_version.setObjectName("label_version")
        self.label_version.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label_version.setWordWrap(True)
        tarjeta.addWidget(self.label_version)

        # Formatos que admite este sistema, como etiquetas
        self.fila_formatos = QWidget()
        ly_formatos = QHBoxLayout(self.fila_formatos)
        ly_formatos.setContentsMargins(0, 6, 0, 6)
        ly_formatos.setSpacing(6)
        ly_formatos.addStretch()
        for formato in self.formatos_disponibles():
            chip = QLabel(formato)
            chip.setObjectName("chip_formato")
            ly_formatos.addWidget(chip)
        ly_formatos.addStretch()
        tarjeta.addWidget(self.fila_formatos)

        self.barra_progreso = QProgressBar()
        self.barra_progreso.setObjectName("barra_progreso")
        self.barra_progreso.setFixedHeight(6)
        self.barra_progreso.setFixedWidth(320)
        self.barra_progreso.setTextVisible(False)
        self.barra_progreso.hide()
        tarjeta.addWidget(self.barra_progreso, alignment=Qt.AlignmentFlag.AlignCenter)
        tarjeta.addSpacing(8)

        botones = QHBoxLayout()
        botones.setSpacing(10)
        botones.addStretch()
        self.btn_volver = QPushButton(self.lang.get("btn_back", "Volver"))
        self.btn_volver.setObjectName("btn_secundario")
        self.btn_volver.setFixedSize(120, 42)
        self.btn_volver.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_volver.clicked.connect(self.estado_inicial)
        self.btn_volver.hide()
        botones.addWidget(self.btn_volver)

        self.btn_abrir = QPushButton(self.lang.get("btn_select", "Select File"))
        self.btn_abrir.setObjectName("btn_primario")
        self.btn_abrir.setFixedSize(210, 42)
        self.btn_abrir.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_abrir.clicked.connect(self.seleccionar_archivo)
        botones.addWidget(self.btn_abrir)

        self.btn_instalar = QPushButton(self.lang.get("btn_install", "Install Now"))
        self.btn_instalar.setObjectName("btn_primario")
        self.btn_instalar.setFixedSize(210, 42)
        self.btn_instalar.setCursor(Qt.CursorShape.PointingHandCursor)
        # Una sola conexión: el modo decide qué hace el botón
        self.btn_instalar.clicked.connect(self.pulsar_boton_principal)
        self.btn_instalar.hide()
        botones.addWidget(self.btn_instalar)
        botones.addStretch()
        tarjeta.addLayout(botones)

        exterior.addWidget(self.contenedor_icono, alignment=Qt.AlignmentFlag.AlignCenter)
        exterior.addStretch()
        self.estado_inicial()

    def setup_view_gestionar(self):
        """Vista del gestor de aplicaciones instaladas"""
        layout = QVBoxLayout(self.vista_gestor)
        layout.setContentsMargins(30, 26, 30, 24)
        layout.setSpacing(14)

        cabecera = QHBoxLayout()
        lbl_t = QLabel(self.lang.get("title_gestor", "Installed Apps"))
        lbl_t.setObjectName("titulo_gestor")
        cabecera.addWidget(lbl_t)
        cabecera.addStretch()
        self.lbl_contador = QLabel("")
        self.lbl_contador.setObjectName("lbl_contador")
        cabecera.addWidget(self.lbl_contador)
        layout.addLayout(cabecera)

        self.txt_busqueda = QLineEdit()
        self.txt_busqueda.setPlaceholderText("🔍  " + self.lang.get("search_placeholder", "Search..."))
        self.txt_busqueda.setObjectName("barra_busqueda")
        self.txt_busqueda.setFixedHeight(38)
        self.txt_busqueda.setClearButtonEnabled(True)
        self.txt_busqueda.textChanged.connect(self.filtrar_aplicaciones)
        layout.addWidget(self.txt_busqueda)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setObjectName("scroll_area")
        self.contenedor_lista = QWidget()
        self.contenedor_lista.setObjectName("contenedor_lista")
        self.lista_layout = QVBoxLayout(self.contenedor_lista)
        self.lista_layout.setContentsMargins(0, 0, 8, 0)
        self.lista_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.lista_layout.setSpacing(6)
        self.scroll.setWidget(self.contenedor_lista)
        layout.addWidget(self.scroll)
        self.secciones = []

    def cambiar_vista(self, index):
        self.stack.setCurrentIndex(index)
        (self.btn_nav_instalar if index == 0 else self.btn_nav_gestionar).setChecked(True)
        if index == 1 and not self.desinstalando:
            self.cargar_lista_apps()

    def formatos_disponibles(self):
        """Formatos que este sistema puede instalar (o activar)."""
        nombres = {"deb": ".deb", "rpm": ".rpm", "flatpak": "Flatpak", "appimage": "AppImage", "snap": "Snap"}
        return [n for m, n in nombres.items()
                if SystemChecker.esta_instalado(m) or SystemChecker.se_puede_activar(m)]

    def estado_inicial(self):
        """Vuelve a la pantalla de bienvenida"""
        if self.instalando and self.manager_actual:
            self.manager_actual.cancelar_operacion()
        self.ruta_archivo = ""
        self.manager_actual = None
        self.instalando = False
        self.modo_boton = "instalar"
        self.btn_abrir.show()
        self.btn_instalar.hide()
        self.btn_instalar.setEnabled(True)
        self.btn_volver.hide()
        self.fila_formatos.show()
        self.label_nombre.setText(self.lang.get("drop_title", "Drop an app here"))
        self.label_version.setText(self.lang.get("drop_subtitle", "or choose the file on your computer"))
        self.set_main_logo("+")
        self.barra_progreso.hide()
        self.barra_progreso.setRange(0, 100)
        self.barra_progreso.setValue(0)
        self.btn_instalar.setStyleSheet("")
        self.btn_instalar.setProperty("variante", "")
        self.repulir(self.btn_instalar)

    @staticmethod
    def repulir(widget):
        """Reaplica la hoja de estilos tras cambiar una propiedad dinámica."""
        widget.style().unpolish(widget)
        widget.style().polish(widget)

    # ------------------------------------------------------------- Instalación

    def preparar_archivo(self, archivo):
        """Detecta el formato, comprueba el soporte del sistema y prepara la pantalla"""
        if not archivo or not os.path.isfile(archivo):
            return
        motor = next((m for ext, m in FORMATOS.items() if archivo.lower().endswith(ext)), None)
        if not motor:
            self.mostrar_aviso(os.path.basename(archivo),
                               self.lang.get("format_not_supported", "Unsupported file type"), "❓")
            return

        self.ruta_archivo = archivo
        self.manager_actual = self.managers[motor]
        self.modo_boton = "instalar"

        # 1. ¿Puede este sistema instalar el formato?
        if not SystemChecker.esta_instalado(motor):
            self.preparar_ui_soporte_faltante(motor)
            return

        # 2. ¿Arquitectura compatible?
        arch_pc = SystemChecker.obtener_arquitectura_sistema()
        arch_app = SystemChecker.obtener_arquitectura_archivo(archivo, motor)
        if not SystemChecker.es_compatible(arch_pc, arch_app):
            msg_error = self.lang.get("arch_error", "Incompatible architecture")
            self.mostrar_aviso(os.path.basename(archivo), f"⚠️ {msg_error}: {arch_app}", "🚫")
            return

        # 3. Flujo normal
        ya_existe = self.manager_actual.esta_instalado(archivo)
        nombre, info_texto = self.manager_actual.obtener_datos(archivo)

        self.btn_abrir.hide()
        self.fila_formatos.hide()
        self.btn_instalar.show()
        self.btn_instalar.setEnabled(True)
        self.btn_volver.show()
        self.label_nombre.setText(nombre)
        self.set_main_logo("📦", forzar_emoji=True)

        if ya_existe:
            self.btn_instalar.setText(self.lang.get("btn_reinstall", "Reinstall"))
            self.btn_instalar.setProperty("variante", "aviso")
            self.repulir(self.btn_instalar)
            listo = self.lang.get("ready_to_install", "ready to install")
            ya = self.lang.get("already_installed", "(Already installed)").strip("() ")
            self.label_version.setText(f"{info_texto.replace(' • ' + listo, '')} • {ya}")
        else:
            self.btn_instalar.setText(self.lang.get("btn_install", "Install Now"))
            self.btn_instalar.setStyleSheet("")
            self.label_version.setText(info_texto)

        # Icono en segundo plano
        threading.Thread(target=self.manager_actual.buscar_icono, args=(archivo,), daemon=True).start()

    def mostrar_aviso(self, titulo, texto, emoji):
        """Pantalla de aviso sin acción posible (formato o arquitectura no válidos)"""
        self.label_nombre.setText(titulo)
        self.label_version.setText(texto)
        self.set_main_logo(emoji, forzar_emoji=True)
        self.btn_abrir.hide()
        self.fila_formatos.hide()
        self.btn_instalar.hide()
        self.btn_volver.show()

    def preparar_ui_soporte_faltante(self, motor):
        """Ofrece instalar Flatpak/Snap si se puede; si no, explica que el formato no es para este sistema"""
        nombre_motor = {"deb": ".deb", "rpm": ".rpm"}.get(motor, motor.capitalize())
        if not SystemChecker.se_puede_activar(motor):
            self.mostrar_aviso(
                f"{nombre_motor} {self.lang.get('support_not_detected', 'support not detected')}",
                self.lang.get("format_unsupported", "This package type is not for your Linux distribution."),
                "⚠️")
            return

        self.label_nombre.setText(f"{nombre_motor} {self.lang.get('support_not_detected', 'Support not detected')}")
        self.label_version.setText(f"{self.lang.get('system_needs', 'Your system needs')} {nombre_motor}.")
        self.set_main_logo("⚠️", forzar_emoji=True)
        self.btn_abrir.hide()
        self.fila_formatos.hide()
        self.btn_instalar.show()
        self.btn_instalar.setEnabled(True)
        self.btn_instalar.setText(f"{self.lang.get('btn_activate', 'Activate')} {nombre_motor}")
        self.btn_instalar.setProperty("variante", "exito")
        self.repulir(self.btn_instalar)
        self.btn_volver.show()
        self.modo_boton = "activar"
        self.motor_pendiente = motor

    def pulsar_boton_principal(self):
        if self.modo_boton == "activar":
            self.activar_soporte_sistema(self.motor_pendiente)
        else:
            self.iniciar_instalacion()

    def activar_soporte_sistema(self, motor):
        """Instala Flatpak/Snap con el gestor de paquetes de la distribución (una sola contraseña)"""
        comando = SystemChecker.comando_activar(motor)
        if not comando:
            return
        self.btn_instalar.setEnabled(False)
        self.label_version.setText(self.lang.get("msg_activating", "Activating support... please wait."))
        self.barra_progreso.setRange(0, 0)  # Barra "ocupada"
        self.barra_progreso.show()

        def tarea():
            ok = subprocess.run(comando).returncode == 0
            self.comunicador.soporte_activado.emit(ok)  # Señal -> la UI la recibe en su hilo

        threading.Thread(target=tarea, daemon=True).start()

    def soporte_activado(self, ok):
        self.barra_progreso.hide()
        self.barra_progreso.setRange(0, 100)
        if not ok:
            QMessageBox.warning(self, "SuperInstall",
                                self.lang.get("activate_failed", "Support could not be activated."))
        archivo = self.ruta_archivo
        self.estado_inicial()
        self.preparar_archivo(archivo)

    def iniciar_instalacion(self):
        """Lanza la instalación, o la cancela si ya está en curso"""
        if not self.manager_actual:
            return
        if not self.instalando:
            self.instalando = True
            self.barra_progreso.setRange(0, 0)  # "Ocupada" hasta que llegue el primer porcentaje
            self.barra_progreso.show()
            self.btn_instalar.setText(self.lang.get("btn_cancel", "Cancel Installation"))
            self.btn_instalar.setProperty("variante", "peligro")
            self.repulir(self.btn_instalar)
            self.btn_volver.hide()
            threading.Thread(target=self.manager_actual.instalar, args=(self.ruta_archivo,), daemon=True).start()
        else:
            self.estado_inicial()  # Cancela el proceso en curso

    def mostrar_resultado(self, exito, mensaje_key):
        """Mensaje final. Se ignora si el usuario ya canceló."""
        if not self.instalando:
            return
        self.barra_progreso.setRange(0, 100)
        self.barra_progreso.setValue(100 if exito else 0)
        texto = self.lang.get(mensaje_key, mensaje_key)
        detalle = getattr(self.manager_actual, "ultimo_error", "") if not exito else ""
        if detalle:
            QMessageBox.warning(self, "SuperInstall", f"{texto}\n\n{detalle}")
        else:
            QMessageBox.information(self, "SuperInstall", texto)
        self.instalando = False
        self.estado_inicial()

    # -------------------------------------------------------- Actualizaciones

    def comprobar_actualizacion(self, manual=False):
        """(Hilo) Consulta la última Release de GitHub."""
        # SUPERINSTALL_FINGIR_VERSION=0.9 permite probar el aviso sin publicar una Release
        version = os.environ.get("SUPERINSTALL_FINGIR_VERSION") or leer_version()
        estado, info = actualizador.consultar(version, forzar=manual)
        if estado == "nueva":
            info["modo"] = actualizador.modo_instalacion()
            self.avisos_act.encontrada.emit(info)
        if manual:
            self.avisos_act.sin_novedades.emit(estado)

    def buscar_actualizacion_manual(self):
        self.btn_buscar_act.setEnabled(False)
        self.btn_buscar_act.setText(self.lang.get("checking_updates", "Checking…"))
        threading.Thread(target=self.comprobar_actualizacion, args=(True,), daemon=True).start()

    def resultado_busqueda_manual(self, estado):
        textos = {"al_dia": self.lang.get("up_to_date", "You're up to date"),
                  "error": self.lang.get("check_failed", "No connection")}
        if estado in textos:
            self.btn_buscar_act.setText(textos[estado])
            QTimer.singleShot(4000, self.restaurar_boton_buscar)
        else:
            self.restaurar_boton_buscar()

    def restaurar_boton_buscar(self):
        self.btn_buscar_act.setText(self.lang.get("btn_check_updates", "Check for updates"))
        self.btn_buscar_act.setEnabled(True)

    def mostrar_actualizacion(self, info):
        self.info_actualizacion = info
        self.lbl_act.setText(self.lang.get("update_available", "A new version of SuperInstall is available: {version}")
                             .replace("{version}", info["version"]))
        automatica = actualizador.se_puede_actualizar(info, info["modo"])
        self.btn_act.setVisible(automatica)
        if info["modo"] == "fuente":
            self.lbl_act.setText(self.lbl_act.text() + "  ·  " + self.lang.get("update_source", "update with git pull"))
        self.btn_act.setEnabled(True)
        self.btn_act.setText(self.lang.get("btn_update", "Update"))
        self.btn_act_cerrar.show()
        self.barra_act.show()

    def abrir_novedades(self):
        if self.info_actualizacion:
            QDesktopServices.openUrl(QUrl(self.info_actualizacion["url"]))

    def pulsar_actualizar(self):
        info = self.info_actualizacion
        if not info:
            return
        if self.btn_act.property("reiniciar"):
            subprocess.Popen(actualizador.comando_reinicio(), start_new_session=True)
            self.close()
            return
        self.btn_act.setEnabled(False)
        self.btn_act_cerrar.hide()
        self.lbl_act.setText(self.lang.get("update_downloading", "Downloading update… {p}%").replace("{p}", "0"))

        def tarea():
            try:
                comando = actualizador.preparar(info, info["modo"], self.avisos_act.progreso.emit)
                self.avisos_act.instalando.emit()
                res = subprocess.run(comando, capture_output=True, text=True)
                if res.returncode == 0:
                    self.avisos_act.terminada.emit(True, "")
                elif res.returncode in (126, 127):  # Cancelada la contraseña de pkexec
                    self.avisos_act.terminada.emit(False, "")
                else:
                    self.avisos_act.terminada.emit(False, (res.stdout + res.stderr).strip()[-400:])
            except Exception as e:
                self.avisos_act.terminada.emit(False, str(e))

        threading.Thread(target=tarea, daemon=True).start()

    def progreso_actualizacion(self, p):
        self.lbl_act.setText(self.lang.get("update_downloading", "Downloading update… {p}%").replace("{p}", str(p)))

    def instalando_actualizacion(self):
        self.lbl_act.setText(self.lang.get("update_installing", "Installing update…"))

    def actualizacion_terminada(self, ok, error):
        if ok:
            self.lbl_act.setText(self.lang.get("update_done", "SuperInstall has been updated to {version}.")
                                 .replace("{version}", self.info_actualizacion["version"]))
            self.btn_act.setText(self.lang.get("btn_restart", "Restart"))
            self.btn_act.setProperty("reiniciar", True)
            self.btn_act.setEnabled(True)
            self.btn_act_notas.hide()
            return
        self.mostrar_actualizacion(self.info_actualizacion)
        if error:
            QMessageBox.warning(self, "SuperInstall",
                                f"{self.lang.get('update_error', 'The update could not be installed.')}\n\n{error}")

    # ----------------------------------------------------------- Utilidades UI

    def set_main_logo(self, fallback_emoji, forzar_emoji=False):
        """Logo de SuperInstall en reposo; un emoji grande en avisos o mientras carga el icono."""
        ruta_logo = get_asset_path("assets/icons/nav_install.png")
        if not forzar_emoji and os.path.exists(ruta_logo):
            self.label_icono.setProperty("emoji", False)
            self.label_icono.setText("")
            self.label_icono.setPixmap(QIcon(ruta_logo).pixmap(QSize(104, 104)))
        else:
            self.label_icono.setProperty("emoji", True)
            self.label_icono.setPixmap(QPixmap())
            self.label_icono.setText(fallback_emoji)
        self.repulir(self.label_icono)

    def actualizar_icono_visual(self, ruta):
        if ruta and os.path.exists(ruta) and self.ruta_archivo:
            pix = QIcon(ruta).pixmap(QSize(112, 112))
            if not pix.isNull():
                self.label_icono.setProperty("emoji", False)
                self.label_icono.setText("")
                self.label_icono.setPixmap(pix)
                self.repulir(self.label_icono)

    def actualizar_progreso(self, v):
        if self.barra_progreso.maximum() == 0:  # Pasar de "ocupada" a porcentaje real
            self.barra_progreso.setRange(0, 100)
        self.barra_progreso.setValue(v)

    def cargar_estilos(self):
        ruta_estilo = get_asset_path("assets/styles/style.qss")
        try:
            with open(ruta_estilo, "r", encoding="utf-8") as f:
                self.setStyleSheet(f.read())
        except OSError:
            print(f"ERROR: No se encontró el archivo de estilos en: {ruta_estilo}")

    # ------------------------------------------------------ Gestor de apps

    def cargar_lista_apps(self):
        while self.lista_layout.count():
            item = self.lista_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        entradas = self.leer_apps_desktop()
        for motor in ("flatpak", "snap"):
            if not SystemChecker.esta_instalado(motor):
                continue
            try:
                for app in self.managers[motor].listar_instalados():
                    entradas.append((app["nombre"], app["id"], app["icono"], motor))
            except Exception as e:
                print(f"Error listando {motor}: {e}")

        # Paquetes .deb/.rpm instalados con SuperInstall que no tienen entrada en el menú
        descripciones = {}
        try:
            for paq in registro.paquetes_sin_menu():
                entradas.append((paq["nombre"], paq["paquete"], paq["icono"], paq["formato"]))
                descripciones[paq["paquete"]] = paq["resumen"]
        except Exception as e:
            print(f"Error leyendo el registro: {e}")

        propias = sorted((e for e in entradas if e[3] != "system"), key=lambda e: e[0].lower())
        sistema = sorted((e for e in entradas if e[3] == "system"), key=lambda e: e[0].lower())

        self.secciones = []
        for clave, defecto, grupo in (("section_user", "Your apps", propias),
                                      ("section_system", "System apps", sistema)):
            if not grupo:
                continue
            titulo = QLabel(self.lang.get(clave, defecto).upper())
            titulo.setObjectName("titulo_seccion")
            self.lista_layout.addWidget(titulo)
            filas = []
            for nombre, ref, icono, tipo in grupo:
                fila = WidgetAppInstalada(nombre, ref, icono, self.confirmar_borrado, self.lang, tipo,
                                          descripciones.get(ref, "") if tipo in ("deb", "rpm") else "")
                self.lista_layout.addWidget(fila)
                filas.append(fila)
            self.secciones.append((titulo, filas))
        self.filtrar_aplicaciones(self.txt_busqueda.text())

    def leer_apps_desktop(self):
        """Apps del menú: (nombre, ruta .desktop, icono, tipo). Las del usuario tapan a las del sistema."""
        vistos, entradas = set(), []
        sistema = ["/usr/local/share/applications/", "/usr/share/applications/"]
        rutas = [os.path.expanduser("~/.local/share/applications/")] + sistema
        for r in rutas:
            if not os.path.isdir(r):
                continue
            for f in sorted(os.listdir(r)):
                if f.endswith(".desktop") and f not in vistos:
                    vistos.add(f)
                    entrada = self.procesar_archivo_desktop(os.path.join(r, f))
                    if not entrada:
                        continue
                    # Un acceso personal que tapa a uno del sistema (p. ej. Chrome con opciones
                    # propias) es la app del sistema: al eliminar, se desinstala el paquete.
                    if entrada[3] == "local":
                        original = next((os.path.join(s, f) for s in sistema
                                         if os.path.exists(os.path.join(s, f))), None)
                        if original:
                            entrada = (entrada[0], original, entrada[2], "system")
                    entradas.append(entrada)
        return entradas

    def procesar_archivo_desktop(self, path):
        datos = {}
        try:
            with open(path, 'r', errors='ignore') as file:
                en_seccion = False
                for linea in file:
                    linea = linea.strip()
                    if linea == "[Desktop Entry]":
                        en_seccion = True
                    elif en_seccion and linea.startswith("["):
                        break
                    elif en_seccion and "=" in linea:
                        clave, valor = linea.split("=", 1)
                        datos.setdefault(clave.strip(), valor.strip())
        except OSError:
            return None

        # Solo aplicaciones visibles en el menú
        if (datos.get("Type", "Application") != "Application" or datos.get("NoDisplay", "").lower() == "true"
                or datos.get("Hidden", "").lower() == "true" or "Name" not in datos):
            return None

        if path.startswith(os.path.expanduser("~")):
            tipo = "appimage" if AppImageManager.es_appimage_de_usuario(path) else "local"
        else:
            tipo = "system"
        icono = self.resolver_ruta_icono(datos.get("Icon", "application-x-executable"))
        return (datos["Name"], path, icono, tipo)

    def filtrar_aplicaciones(self, texto):
        texto = texto.lower().strip()
        total = 0
        for titulo, filas in self.secciones:
            visibles = 0
            for fila in filas:
                ver = texto in fila.lbl_nombre.text().lower()
                fila.setVisible(ver)
                visibles += ver
            titulo.setVisible(visibles > 0)
            total += visibles
        self.lbl_contador.setText(self.lang.get("apps_count", "{n} apps").replace("{n}", str(total)))

    def bloquear_eliminar(self, fila_activa, nombre=""):
        """Bloquea todos los botones Eliminar mientras hay una desinstalación en marcha."""
        ocupado = fila_activa is not None
        self.desinstalando = ocupado
        barra = self.scroll.verticalScrollBar()
        posicion = barra.value()  # Que la lista no se mueva al (des)activar botones
        for _, filas in self.secciones:
            for fila in filas:
                fila.btn_eliminar.setEnabled(not ocupado)
                if fila is fila_activa or not ocupado:
                    fila.marcar_eliminando(fila is fila_activa)
        if ocupado:
            self.lbl_contador.setText(self.lang.get("deleting_app", "Removing {name}…").replace("{name}", nombre))
        else:
            self.filtrar_aplicaciones(self.txt_busqueda.text())
        barra.setValue(posicion)
        QTimer.singleShot(0, lambda: barra.setValue(posicion))

    def confirmar_borrado(self, nombre, ruta_o_id, tipo_app):
        if self.desinstalando:
            return
        if not self.pedir_confirmacion_borrado(nombre):
            return
        if self.desinstalando:  # Por si la lista cambió mientras el diálogo estaba abierto
            return

        por_paquete = tipo_app in ("deb", "rpm")  # Registrados sin entrada en el menú: ref = nombre del paquete
        if tipo_app in ("flatpak", "snap", "appimage", "deb", "rpm"):
            manager = self.managers[tipo_app]
        elif tipo_app == "local":
            manager = None  # Solo un acceso directo del usuario
        elif SystemChecker.esta_instalado("deb"):
            manager = self.managers["deb"]
        elif SystemChecker.esta_instalado("rpm"):
            manager = self.managers["rpm"]
        else:
            QMessageBox.information(self, "SuperInstall",
                                    self.lang.get("delete_not_supported", "Use your distribution's software center to remove this app."))
            return

        fila_activa = next((f for _, filas in self.secciones for f in filas
                            if f.ref == ruta_o_id and f.tipo_app == tipo_app), None)
        if fila_activa is None or fila_activa.lbl_nombre.text() != nombre:
            return  # La fila ya no es la que el usuario confirmó: no borramos nada
        self.fila_eliminando = fila_activa
        self.bloquear_eliminar(fila_activa, nombre)

        def tarea():
            if manager is None:
                try:
                    os.remove(ruta_o_id)
                    ok, motivo = True, ""
                except OSError:
                    ok, motivo = False, "delete_error"
                afectados = ""
            else:
                ok = manager.desinstalar_paquete(ruta_o_id) if por_paquete else manager.desinstalar(ruta_o_id)
                motivo = "" if ok else getattr(manager, "motivo", "delete_error")
                afectados = ", ".join(getattr(manager, "afectados", [])[:12])
            self.avisos_gestor.desinstalacion_terminada.emit(ok, motivo, afectados)

        threading.Thread(target=tarea, daemon=True).start()

    def pedir_confirmacion_borrado(self, nombre):
        """Confirmación con 'Cancelar' por defecto: un clic o un Enter de más no borran nada."""
        caja = QMessageBox(self)
        caja.setIcon(QMessageBox.Icon.Warning)
        caja.setWindowTitle(self.lang.get("title_delete", "Delete"))
        caja.setText(f"{self.lang.get('msg_confirm_delete', 'Delete')} {nombre}?")
        btn_borrar = caja.addButton(self.lang.get("btn_delete_named", "Remove {name}").replace("{name}", nombre),
                                    QMessageBox.ButtonRole.DestructiveRole)
        btn_cancelar = caja.addButton(self.lang.get("btn_cancel_short", "Cancel"), QMessageBox.ButtonRole.RejectRole)
        caja.setDefaultButton(btn_cancelar)
        caja.setEscapeButton(btn_cancelar)
        btn_cancelar.setFocus()
        caja.exec()
        return caja.clickedButton() is btn_borrar

    def resultado_desinstalacion(self, ok, motivo, afectados):
        fila = getattr(self, "fila_eliminando", None)
        self.fila_eliminando = None
        if ok:
            # La fila se queda en su sitio como "Eliminada" y todo sigue bloqueado un momento:
            # así la lista no se reordena justo debajo del ratón.
            if fila is not None:
                fila.marcar_eliminada()
            self.lbl_contador.setText(self.lang.get("deleted_app", "Removed"))
            QTimer.singleShot(1800, self.terminar_borrado)
            return
        self.bloquear_eliminar(None)
        texto = self.lang.get(motivo, self.lang.get("delete_error", "The app could not be removed."))
        if afectados:
            texto += f"\n\n{afectados}"
        QMessageBox.warning(self, self.lang.get("title_delete", "Delete"), texto)

    def terminar_borrado(self):
        self.desinstalando = False
        barra = self.scroll.verticalScrollBar()
        posicion = barra.value()
        self.cargar_lista_apps()
        # Tras recargar, seguir más o menos donde estaba el usuario (no volver arriba)
        QTimer.singleShot(0, lambda: barra.setValue(min(posicion, barra.maximum())))

    def resolver_ruta_icono(self, nombre_icono):
        if os.path.isabs(nombre_icono) and os.path.exists(nombre_icono):
            return nombre_icono
        rutas = ["/usr/share/pixmaps", "/usr/share/icons/hicolor/scalable/apps",
                 "/usr/share/icons/hicolor/48x48/apps", "/usr/share/icons/hicolor/128x128/apps",
                 os.path.expanduser("~/.local/share/icons")]
        for ruta in rutas:
            for ext in (".png", ".svg", ".xpm"):
                posible = os.path.join(ruta, f"{nombre_icono}{ext}")
                if os.path.exists(posible):
                    return posible
        return nombre_icono

    # ------------------------------------------------------ Arrastrar y soltar

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() and not self.instalando:
            event.accept()
            self.contenedor_icono.setProperty("arrastrando", True)
            self.repulir(self.contenedor_icono)
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        self.contenedor_icono.setProperty("arrastrando", False)
        self.repulir(self.contenedor_icono)

    def dropEvent(self, event):
        self.contenedor_icono.setProperty("arrastrando", False)
        self.repulir(self.contenedor_icono)
        urls = [u for u in event.mimeData().urls() if u.isLocalFile()]
        if not urls:
            return
        self.cambiar_vista(0)
        self.estado_inicial()
        self.preparar_archivo(urls[0].toLocalFile())

    def seleccionar_archivo(self):
        filtro = "Apps (*.deb *.rpm *.AppImage *.appimage *.flatpak *.flatpakref *.snap)"
        archivo, _ = QFileDialog.getOpenFileName(self, self.lang.get("btn_select", "Open"), "", filtro)
        if archivo:
            self.preparar_archivo(archivo)
