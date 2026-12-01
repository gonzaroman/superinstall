import os
import subprocess
import tarfile

from .base import BaseManager, carpeta_temporal
from core import registro


class DebManager(BaseManager):
    """Paquetes .deb (Debian, Ubuntu, Mint, Zorin, Pop!_OS…) mediante apt-get."""

    def _campos(self, ruta_archivo, *campos):
        salida = subprocess.check_output(["dpkg-deb", "-f", ruta_archivo, *campos], text=True, timeout=15)
        datos = {}
        for linea in salida.splitlines():
            if ": " in linea:
                clave, valor = linea.split(": ", 1)
                datos[clave] = valor.strip()
        return datos

    def nombre_paquete(self, ruta_archivo):
        try:
            # Se piden dos campos: con uno solo, dpkg-deb devuelve el valor sin "Package: "
            return self._campos(ruta_archivo, "Package", "Version").get("Package")
        except Exception:
            return None

    def obtener_datos(self, ruta_archivo):
        """Nombre, versión y peso del .deb."""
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
        """Extrae el icono más grande que encuentre dentro del .deb."""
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

            # Extraemos ese único archivo leyendo el tar interno en streaming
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
            print(f"Error extrayendo icono DEB: {e}")

    def instalar(self, ruta_archivo):
        """apt-get resuelve e instala las dependencias que falten."""
        comando = ["pkexec", "apt-get", "install", "-y", "-o", "Dpkg::Progress-Fancy=1",
                   os.path.abspath(ruta_archivo)]
        exito = self.ejecutar_comando_con_progreso(comando, r"Progress: \[ *(\d+)%\]")
        if exito:
            # Lo apuntamos para poder verlo y quitarlo aunque no tenga entrada en el menú
            try:
                registro.registrar("deb", self.nombre_paquete(ruta_archivo), getattr(self, "icono_extraido", None))
            except OSError as e:
                print(f"No se pudo registrar el paquete: {e}")
        self.emitir_resultado(exito)

    # --- Desinstalación (desde el gestor de apps) ---

    @staticmethod
    def paquete_de_archivo(ruta):
        """Paquete dueño de un archivo instalado (p. ej. un .desktop), o None."""
        res = subprocess.run(["dpkg-query", "-S", ruta], capture_output=True, text=True)
        if res.returncode != 0 or ":" not in res.stdout:
            return None
        # Formato: "paquete[:arq]: /ruta"
        return res.stdout.split(": ", 1)[0].split(",")[0].strip()

    def comprobar_desinstalacion(self, paquete):
        """
        Simula la desinstalación. Devuelve (permitido, clave_mensaje, paquetes_afectados).
        Impide quitar paquetes esenciales o que arrastren a otros (p. ej. el escritorio).
        """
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
        """Quita el paquete dueño del .desktop, solo si es seguro hacerlo."""
        self.motivo = "delete_error"
        self.afectados = []
        paquete = self.paquete_de_archivo(ruta_desktop)
        if not paquete:
            self.motivo = "delete_unknown_owner"
            return False
        return self.desinstalar_paquete(paquete)

    def desinstalar_paquete(self, paquete):
        """Quita un paquete por su nombre, solo si es seguro hacerlo."""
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
