import os
import shutil
import subprocess

from .base import BaseManager
from core import registro


class RpmManager(BaseManager):
    @staticmethod
    def _gestor():
        if shutil.which("dnf"):
            return "dnf"
        if shutil.which("zypper"):
            return "zypper"
        return None

    def _consulta(self, ruta_archivo, formato):
        return subprocess.check_output(
            ["rpm", "-qp", "--nosignature", "--qf", formato, ruta_archivo],
            text=True, stderr=subprocess.DEVNULL, timeout=15,
        ).strip()

    def nombre_paquete(self, ruta_archivo):
        try:
            return self._consulta(ruta_archivo, "%{NAME}")
        except Exception:
            return None

    def obtener_datos(self, ruta_archivo):
        peso = self.obtener_tamano_archivo(ruta_archivo)
        txt_tipo = self.lang.get("type_rpm", "RPM Package")
        try:
            nombre, version = self._consulta(ruta_archivo, "%{NAME}\n%{VERSION}-%{RELEASE}").split("\n", 1)
            txt_estado = self.lang.get("ready_to_install", "ready to install")
            return nombre.capitalize(), f"{txt_tipo} • v{version} • {peso} • {txt_estado}"
        except Exception:
            txt_err = self.lang.get("error_metadata", "Error reading metadata")
            return txt_tipo, f"{txt_err} • {peso}"

    def buscar_icono(self, ruta_archivo):
        self.comunicador.icono_listo.emit("")

    def instalar(self, ruta_archivo):
        ruta = os.path.abspath(ruta_archivo)
        gestor = self._gestor()
        if gestor == "dnf":
            comando = ["pkexec", "dnf", "install", "-y", ruta]
        elif gestor == "zypper":
            comando = ["pkexec", "zypper", "--non-interactive", "install", "--allow-unsigned-rpm", ruta]
        else:
            self.emitir_resultado(False)
            return
        # dnf/zypper print no reliable percentage outside a terminal: the UI shows a busy bar.
        exito = self.ejecutar_comando_con_progreso(comando)
        if exito:
            try:
                registro.registrar("rpm", self.nombre_paquete(ruta_archivo))
            except OSError as e:
                print(f"Could not record the package: {e}")
        self.emitir_resultado(exito)


    @staticmethod
    def paquete_de_archivo(ruta):
        res = subprocess.run(["rpm", "-qf", "--qf", "%{NAME}", ruta], capture_output=True, text=True)
        return res.stdout.strip() if res.returncode == 0 and res.stdout.strip() else None

    def desinstalar(self, ruta_desktop):
        self.motivo = "delete_error"
        self.afectados = []
        paquete = self.paquete_de_archivo(ruta_desktop)
        if not paquete:
            self.motivo = "delete_unknown_owner"
            return False
        return self.desinstalar_paquete(paquete)

    def desinstalar_paquete(self, paquete):
        self.motivo = "delete_error"
        self.afectados = []
        prueba = subprocess.run(["rpm", "-e", "--test", paquete], capture_output=True, text=True)
        # rpm -e --test fails if other packages depend on this one.
        if prueba.returncode != 0:
            self.motivo = "delete_blocked_deps"
            self.afectados = [l.split()[-1] for l in prueba.stderr.splitlines() if "needed by" in l] or [paquete]
            return False
        gestor = self._gestor()
        if gestor == "dnf":
            comando = ["pkexec", "dnf", "remove", "-y", paquete]
        elif gestor == "zypper":
            comando = ["pkexec", "zypper", "--non-interactive", "remove", paquete]
        else:
            comando = ["pkexec", "rpm", "-e", paquete]
        ok = subprocess.run(comando).returncode == 0
        if ok:
            registro.olvidar("rpm", paquete)
        return ok

    def esta_instalado(self, ruta_archivo):
        paquete = self.nombre_paquete(ruta_archivo)
        if not paquete:
            return False
        return subprocess.run(["rpm", "-q", paquete], capture_output=True).returncode == 0
