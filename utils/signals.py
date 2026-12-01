from utils.qt import QObject, Signal


class Comunicador(QObject):
    """
    Sistema de mensajería centralizado.
    Permite que los managers (que trabajan en hilos) envíen actualizaciones a la UI.
    """
    icono_listo = Signal(str)                   # Ruta del icono extraído
    progreso_actualizado = Signal(int)          # Porcentaje 0-100
    instalacion_completada = Signal(bool, str)  # (Éxito, clave del mensaje)
    soporte_activado = Signal(bool)             # Resultado de instalar Flatpak/Snap
