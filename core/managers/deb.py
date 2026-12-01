import os
import subprocess
import tarfile

from .base import BaseManager, carpeta_temporal
from core import registro


class DebManager(BaseManager):
    def _campos(self, ruta_archivo, *campos):
        salida = subprocess.check_output(["dpkg-deb", "-f", ruta_archivo, *campos], text=True, timeout=15)
        datos = {}
        for linea in salida.splitlines():
            if ": " in linea:
                clave, valor = linea.split(": ", 1)
                datos[clave] = valor.strip()
        return datos

    # Two fields on purpose: with a single field dpkg-deb prints the bare value, without "Package: ".
    def nombre_paquete(self, ruta_archivo):
        try:
            return self._campos(ruta_archivo, "Package", "Version").get("Package")
        except Exception:
            return None

    def obtener_datos(self, ruta_archivo):
        peso = self.obtener_tamano_archivo(ruta_archivo)
        txt_tipo = self.lang.get("type_debian", "Debian Package")
        try:
            datos = self._campos(ruta_archivo, "Package", "Version")
            nombre = datos.get("Package", "App")
            version = datos.get("Version", "?")
            txt_estado = self.lang.get("ready_to_install", "ready to install")
            return nombre.capitalize(), f"{txt_tipo} • v{version} • {peso} • {txt_estado}"
        except Exception:
            txt_err = self.lang.get("error_metadata", "Error reading metadata")
            return txt_tipo, f"{txt_err} • {peso}"

    def buscar_icono(self, ruta_deb):
        self.icono_extraido = None
        try:
            listado = subprocess.run(["dpkg-deb", "-c", ruta_deb], capture_output=True, text=True, timeout=20).stdout
            rutas = [l.split()[-1] for l in listado.splitlines() if l.split()]
            imagenes = [r for r in rutas if r.lower().endswith((".png", ".svg"))]

            def puntuacion(ruta):
                r = ruta.lower()
                if "scalable" in r: return 4
                if "512" in r or "256" in r: return 3
                if "128" in r: return 2
                if "icon" in r or "logo" in r or "pixmaps" in r: return 1
                return 0

            candidatas = sorted((p for p in imagenes if puntuacion(p) > 0), key=puntuacion, reverse=True)
            if not candidatas:
                return
            elegido = candidatas[0]
            destino = os.path.join(carpeta_temporal("icono-deb"), "icon" + os.path.splitext(elegido)[1])

            proc = subprocess.Popen(["dpkg-deb", "--fsys-tarfile", ruta_deb], stdout=subprocess.PIPE)
            try:
                with tarfile.open(fileobj=proc.stdout, mode="r|*") as tar:
                    for miembro in tar:
                        if miembro.name == elegido and miembro.isfile():
                            with tar.extractfile(miembro) as origen, open(destino, "wb") as salida:
                                salida.write(origen.read())
                            self.icono_extraido = destino
                            self.comunicador.icono_listo.emit(destino)
                            break
            finally:
                proc.kill()
                proc.wait()
        except Exception as e:
            print(f"Error extracting .deb icon: {e}")

    def instalar(self, ruta_archivo):
        comando = ["pkexec", "apt-get", "install", "-y", "-o", "Dpkg::Progress-Fancy=1",
                   os.path.abspath(ruta_archivo)]
        exito = self.ejecutar_comando_con_progreso(comando, r"Progress: \[ *(\d+)%\]")
        if exito:
            try:
                registro.registrar("deb", self.nombre_paquete(ruta_archivo), getattr(self, "icono_extraido", None))
            except OSError as e:
                print(f"Could not record the package: {e}")
        self.emitir_resultado(exito)


    @staticmethod
    def paquete_de_archivo(ruta):
        res = subprocess.run(["dpkg-query", "-S", ruta], capture_output=True, text=True)
        if res.returncode != 0 or ":" not in res.stdout:
            return None
        return res.stdout.split(": ", 1)[0].split(",")[0].strip()

    # Simulates the removal and refuses essential packages or removals that take other packages
    # with them (e.g. removing Files would remove part of the desktop).
    def comprobar_desinstalacion(self, paquete):
        info = subprocess.run(["dpkg-query", "-W", "-f", "${Essential} ${Priority}", paquete],
                              capture_output=True, text=True).stdout.split()
        if info and (info[0] == "yes" or (len(info) > 1 and info[1] in ("required", "important"))):
            return False, "delete_blocked_system", [paquete]

        sim = subprocess.run(["apt-get", "-s", "remove", paquete], capture_output=True, text=True,
                             env={**os.environ, "LC_ALL": "C"})
        afectados = [l.split()[1] for l in sim.stdout.splitlines() if l.startswith("Remv ")]
        if len(afectados) > 1:
            return False, "delete_blocked_deps", afectados
        return True, "", afectados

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
        permitido, motivo, afectados = self.comprobar_desinstalacion(paquete)
        self.afectados = afectados
        if not permitido:
            self.motivo = motivo
            return False
        res = subprocess.run(["pkexec", "apt-get", "remove", "-y", paquete])
        if res.returncode == 0:
            registro.olvidar("deb", paquete)
        return res.returncode == 0

    def esta_instalado(self, ruta_archivo):
        paquete = self.nombre_paquete(ruta_archivo)
        if not paquete:
            return False
        res = subprocess.run(["dpkg-query", "-W", "-f", "${Status}", paquete], capture_output=True, text=True)
        return res.returncode == 0 and res.stdout.strip().endswith(" installed")
