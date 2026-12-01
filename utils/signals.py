from utils.qt import QObject, Signal


class Comunicador(QObject):
    icono_listo = Signal(str)
    progreso_actualizado = Signal(int)
    instalacion_completada = Signal(bool, str)
    soporte_activado = Signal(bool)
