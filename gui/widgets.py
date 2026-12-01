import os

from utils.qt import QFrame, QHBoxLayout, QVBoxLayout, QLabel, QPushButton, Qt, QSize, QPixmap, QIcon

ETIQUETAS_TIPO = {
    "flatpak": "Flatpak",
    "snap": "Snap",
    "appimage": "AppImage",
    "local": "Local",
    "system": "System",
    "deb": ".deb",
    "rpm": ".rpm",
}


def cargar_icono(icono_ref, tam=40):
    icono_str = str(icono_ref) if icono_ref else ""
    pixmap = None
    if os.path.isabs(icono_str) and os.path.exists(icono_str):
        pixmap = QIcon(icono_str).pixmap(QSize(tam, tam))
    if (pixmap is None or pixmap.isNull()) and icono_str:
        nombre = os.path.basename(icono_str)
        for sufijo in (".png", ".svg", ".xpm"):
            if nombre.endswith(sufijo):
                nombre = nombre[: -len(sufijo)]
        tema = QIcon.fromTheme(nombre)
        if not tema.isNull():
            pixmap = tema.pixmap(QSize(tam, tam))
    if pixmap is None or pixmap.isNull():
        pixmap = QIcon.fromTheme("application-x-executable").pixmap(QSize(tam, tam))
    return pixmap


class WidgetAppInstalada(QFrame):
    def __init__(self, nombre, ruta_desktop, icono_ref, callback_borrar, lang, tipo_app, descripcion=""):
        super().__init__()
        self.tipo_app = tipo_app
        self.setObjectName("widget_app")
        self.setFixedHeight(64)

        fila = QHBoxLayout(self)
        fila.setContentsMargins(14, 8, 14, 8)
        fila.setSpacing(14)

        self.lbl_icono = QLabel()
        self.lbl_icono.setObjectName("lbl_icono_app")
        self.lbl_icono.setFixedSize(40, 40)
        self.lbl_icono.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pixmap = cargar_icono(icono_ref, 40)
        if pixmap and not pixmap.isNull():
            self.lbl_icono.setPixmap(pixmap)
        else:
            self.lbl_icono.setText("📦")
        fila.addWidget(self.lbl_icono)

        textos = QVBoxLayout()
        textos.setSpacing(3)
        textos.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        self.lbl_nombre = QLabel(nombre)
        self.lbl_nombre.setObjectName("lbl_nombre_app")
        self.lbl_nombre.setToolTip(f"{nombre}\n{descripcion}" if descripcion else nombre)
        self.setToolTip(descripcion)
        textos.addWidget(self.lbl_nombre)

        self.lbl_badge = QLabel(lang.get(f"badge_{tipo_app}", ETIQUETAS_TIPO.get(tipo_app, tipo_app)))
        self.lbl_badge.setObjectName("badge_tipo")
        self.lbl_badge.setProperty("tipo", tipo_app)
        textos.addWidget(self.lbl_badge, alignment=Qt.AlignmentFlag.AlignLeft)
        fila.addLayout(textos, 1)

        self.ref = ruta_desktop
        self.texto_boton = lang.get("btn_delete", "Remove")
        self.texto_ocupado = lang.get("btn_deleting", "Removing…")
        self.texto_eliminada = lang.get("btn_deleted", "Removed")
        self.btn_eliminar = QPushButton(self.texto_boton)
        self.btn_eliminar.setObjectName("btn_eliminar_app")
        self.btn_eliminar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_eliminar.setFixedHeight(30)
        self.btn_eliminar.setMinimumWidth(96)
        # No keyboard focus: when the button gets disabled Qt would move focus and scroll the list to the end.
        self.btn_eliminar.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_eliminar.clicked.connect(lambda: callback_borrar(nombre, ruta_desktop, tipo_app))
        fila.addWidget(self.btn_eliminar)

    def marcar_eliminada(self):
        self.btn_eliminar.setEnabled(False)
        self.btn_eliminar.setText(self.texto_eliminada)
        self.setProperty("eliminando", False)
        self.setProperty("eliminada", True)
        self.style().unpolish(self)
        self.style().polish(self)

    def marcar_eliminando(self, activo):
        self.btn_eliminar.setText(self.texto_ocupado if activo else self.texto_boton)
        self.setProperty("eliminando", activo)
        self.style().unpolish(self)
        self.style().polish(self)
