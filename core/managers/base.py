import os
import re
import signal
import subprocess
import tempfile
from abc import ABC, abstractmethod


def carpeta_temporal(nombre):
    """Carpeta temporal propia del usuario (evita choques entre usuarios en /tmp)."""
    ruta = os.path.join(tempfile.gettempdir(), f"superinstall-{os.getuid()}", nombre)
    os.makedirs(ruta, exist_ok=True)
    return ruta


class BaseManager(ABC):
    def __init__(self, comunicador, lang):
        self.comunicador = comunicador
        self.lang = lang
        self.proceso_actual = None
        self.ultimo_error = ""

    def ejecutar_comando_con_progreso(self, comando, patron_regex=None):
        """
        Ejecuta un comando (lista de argumentos, sin shell) leyendo su salida línea a
        línea. Si una línea encaja con patron_regex, su primer grupo se envía como
        porcentaje de progreso a la interfaz. Devuelve True si terminó bien.
        """
        self.ultimo_error = ""
        ultimas_lineas = []
        try:
            self.proceso_actual = subprocess.Popen(
                comando,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                start_new_session=True,  # Permite cancelar todo el grupo de procesos
            )
            for linea in self.proceso_actual.stdout:
                linea = linea.strip()
                if not linea:
                    continue
                print(linea)
                ultimas_lineas = (ultimas_lineas + [linea])[-5:]
                if patron_regex:
                    match = re.search(patron_regex, linea)
                    if match:
                        try:
                            self.comunicador.progreso_actualizado.emit(min(100, int(match.group(1))))
                        except (ValueError, IndexError):
                            pass

            proceso = self.proceso_actual
            if proceso is None:  # Cancelado por el usuario
                return False
            proceso.wait()
            if proceso.returncode != 0:
                # 126/127 = el usuario canceló la contraseña de pkexec
                self.ultimo_error = "\n".join(ultimas_lineas)
            return proceso.returncode == 0
        except Exception as e:
            print(f"Error ejecutando comando: {e}")
            self.ultimo_error = str(e)
            return False
        finally:
            self.proceso_actual = None

    def cancelar_operacion(self):
        proceso = self.proceso_actual
        self.proceso_actual = None
        if proceso:
            try:
                # Mata pkexec y todos sus hijos (apt, dnf, flatpak…)
                os.killpg(os.getpgid(proceso.pid), signal.SIGKILL)
                print(">>> Proceso cancelado por el usuario.")
            except ProcessLookupError:
                pass
            except Exception as e:
                print(f"Error al cancelar: {e}")

    def obtener_tamano_archivo(self, ruta_archivo):
        """Tamaño legible (KB/MB/GB)."""
        try:
            tam = os.path.getsize(ruta_archivo)
            if tam < 1024 * 1024:
                return f"{tam / 1024:.1f} KB"
            if tam < 1024 ** 3:
                return f"{tam / (1024 * 1024):.1f} MB"
            return f"{tam / 1024 ** 3:.2f} GB"
        except OSError:
            return self.lang.get("unknown_size", "Unknown size")

    def emitir_resultado(self, exito):
        self.comunicador.instalacion_completada.emit(exito, "install_success" if exito else "install_error")

    # --- MÉTODOS ABSTRACTOS (A implementar por cada formato) ---
    @abstractmethod
    def obtener_datos(self, ruta_archivo): pass

    @abstractmethod
    def buscar_icono(self, ruta_archivo): pass

    @abstractmethod
    def instalar(self, ruta_archivo): pass

    @abstractmethod
    def desinstalar(self, identificador): pass

    @abstractmethod
    def esta_instalado(self, ruta_archivo): pass
