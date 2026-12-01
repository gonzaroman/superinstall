import os
import re
import shutil
import subprocess

from .base import BaseManager, carpeta_temporal


def _nombre_desde_archivo(ruta_archivo):
    """'Obsidian-1.5.3.AppImage' -> 'Obsidian'"""
    base = re.sub(r"\.appimage$", "", os.path.basename(ruta_archivo), flags=re.IGNORECASE)
    return re.split(r"[-_ ]", base)[0].capitalize() or "App"


def _hay_fuse2():
    """Las AppImage clásicas necesitan libfuse.so.2, ausente por defecto en muchas distros nuevas."""
    try:
        salida = subprocess.run(["ldconfig", "-p"], capture_output=True, text=True).stdout
        if "libfuse.so.2" in salida:
            return True
    except FileNotFoundError:
        pass
    return any(os.path.exists(os.path.join(d, "libfuse.so.2"))
               for d in ("/usr/lib", "/usr/lib64", "/lib", "/lib64",
                         "/usr/lib/x86_64-linux-gnu", "/lib/x86_64-linux-gnu",
                         "/usr/lib/aarch64-linux-gnu"))


class AppImageManager(BaseManager):
    def __init__(self, comunicador, lang):
        super().__init__(comunicador, lang)
        self.ruta_icono_extraido = ""

    def obtener_datos(self, ruta_archivo):
        peso = self.obtener_tamano_archivo(ruta_archivo)
        txt_tipo = self.lang.get("type_appimage", "AppImage")
        txt_estado = self.lang.get("ready_to_install", "ready to install")
        return _nombre_desde_archivo(ruta_archivo), f"{txt_tipo} • {peso} • {txt_estado}"

    def buscar_icono(self, ruta_appimage):
        """Extrae el icono de la AppImage (primero lo rápido, luego todo si hace falta)."""
        self.ruta_icono_extraido = ""
        ruta_temp = carpeta_temporal("appdir")
        shutil.rmtree(ruta_temp, ignore_errors=True)
        os.makedirs(ruta_temp, exist_ok=True)
        root_extract = os.path.join(ruta_temp, "squashfs-root")

        try:
            os.chmod(ruta_appimage, 0o755)
        except OSError:
            pass

        icono = None
        for patron in (".DirIcon", "*.png", "*.svg"):
            try:
                subprocess.run([ruta_appimage, "--appimage-extract", patron], cwd=ruta_temp,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
            except Exception:
                continue
            if os.path.exists(root_extract):
                icono = self._buscar_mejor_icono(root_extract)
                if icono:
                    break

        if not icono:
            try:
                subprocess.run([ruta_appimage, "--appimage-extract"], cwd=ruta_temp,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
                icono = self._buscar_mejor_icono(root_extract) if os.path.exists(root_extract) else None
            except Exception:
                icono = None

        if icono:
            try:
                icono = os.path.realpath(icono)  # .DirIcon suele ser un enlace simbólico
                ext = os.path.splitext(icono)[1] or ".png"
                ruta_preview = os.path.join(carpeta_temporal("icono-appimage"), "icon" + ext)
                shutil.copy2(icono, ruta_preview)
                self.ruta_icono_extraido = ruta_preview
                self.comunicador.icono_listo.emit(ruta_preview)
            except Exception as e:
                print(f"Error copiando icono AppImage: {e}")

    def _buscar_mejor_icono(self, root_extract):
        prioritarias = [".DirIcon", "usr/share/icons/hicolor/256x256/apps",
                        "usr/share/icons/hicolor/scalable/apps", "usr/share/pixmaps", "."]
        for ruta_rel in prioritarias:
            ruta = os.path.join(root_extract, ruta_rel)
            if not os.path.exists(ruta):
                continue
            try:
                if os.path.isfile(ruta):
                    archivos = [ruta]
                else:
                    archivos = [os.path.join(ruta, f) for f in os.listdir(ruta)
                                if f.lower().endswith((".png", ".svg"))]
                for archivo in archivos:
                    real = os.path.realpath(archivo)
                    if os.path.isfile(real) and os.path.getsize(real) > 1000:
                        return archivo
            except OSError:
                continue

        candidatos = []
        for root, dirs, files in os.walk(root_extract):
            if root.replace(root_extract, "").count(os.sep) > 2:
                dirs[:] = []
                continue
            for f in files:
                if f.lower().endswith((".png", ".svg")):
                    ruta = os.path.join(root, f)
                    try:
                        tam = os.path.getsize(ruta)
                        if tam > 1000:
                            candidatos.append((tam, ruta))
                    except OSError:
                        continue
        return max(candidatos)[1] if candidatos else None

    def instalar(self, ruta_archivo):
        """Copia a ~/Applications y crea su acceso en el menú (sin permisos de administrador)."""
        dest_bin = os.path.expanduser("~/Applications")
        dest_apps = os.path.expanduser("~/.local/share/applications")
        dest_icons = os.path.expanduser("~/.local/share/icons")
        for d in (dest_bin, dest_apps, dest_icons):
            os.makedirs(d, exist_ok=True)

        nombre_app = _nombre_desde_archivo(ruta_archivo)
        nombre_limpio = re.sub(r"[^a-z0-9_.-]", "_", nombre_app.lower())
        ruta_ejecutable = os.path.join(dest_bin, os.path.basename(ruta_archivo))

        try:
            self.comunicador.progreso_actualizado.emit(10)
            if os.path.abspath(ruta_archivo) != os.path.abspath(ruta_ejecutable):
                shutil.copy2(ruta_archivo, ruta_ejecutable)
            os.chmod(ruta_ejecutable, 0o755)
            self.comunicador.progreso_actualizado.emit(70)

            ruta_icon_final = "application-x-executable"
            if self.ruta_icono_extraido and os.path.exists(self.ruta_icono_extraido):
                ruta_icon_final = os.path.join(dest_icons, nombre_limpio + os.path.splitext(self.ruta_icono_extraido)[1])
                shutil.copy2(self.ruta_icono_extraido, ruta_icon_final)

            # Sin FUSE 2 la AppImage no arranca: la lanzamos en modo "extraer y ejecutar"
            exec_line = f'"{ruta_ejecutable}"' if _hay_fuse2() else f'env APPIMAGE_EXTRACT_AND_RUN=1 "{ruta_ejecutable}"'
            ruta_desktop = os.path.join(dest_apps, f"appimage-{nombre_limpio}.desktop")
            with open(ruta_desktop, "w") as f:
                f.write("[Desktop Entry]\n"
                        "Type=Application\n"
                        f"Name={nombre_app}\n"
                        f"Exec={exec_line} %U\n"
                        f"Icon={ruta_icon_final}\n"
                        "Terminal=false\n"
                        "Categories=Utility;\n"
                        "X-SuperInstall=AppImage\n")
            os.chmod(ruta_desktop, 0o755)
            self.comunicador.progreso_actualizado.emit(100)
            self.emitir_resultado(True)
        except Exception as e:
            print(f"Error instalando AppImage: {e}")
            self.emitir_resultado(False)

    @staticmethod
    def es_appimage_de_usuario(ruta_desktop):
        """¿Este .desktop lanza una AppImage de ~/Applications?"""
        try:
            with open(ruta_desktop, errors="ignore") as f:
                contenido = f.read()
        except OSError:
            return False
        return "X-SuperInstall=AppImage" in contenido or (
            "Exec=" in contenido and ".appimage" in contenido.lower()
            and os.path.expanduser("~/Applications") in contenido)

    def desinstalar(self, ruta_desktop):
        """Borra la AppImage, su icono y su acceso (solo archivos del usuario)."""
        self.motivo = "delete_error"
        try:
            binario, icono = "", ""
            with open(ruta_desktop, errors="ignore") as f:
                for linea in f:
                    linea = linea.strip()
                    if linea.startswith("Exec="):
                        m = re.search(r'"([^"]+)"', linea)
                        binario = m.group(1) if m else linea.split("=", 1)[1].split()[0]
                    elif linea.startswith("Icon="):
                        icono = linea.split("=", 1)[1]
            carpeta_apps = os.path.expanduser("~/Applications")
            if binario and os.path.abspath(binario).startswith(carpeta_apps + os.sep) and os.path.exists(binario):
                os.remove(binario)
            carpeta_iconos = os.path.expanduser("~/.local/share/icons")
            if icono and os.path.abspath(icono).startswith(carpeta_iconos + os.sep) and os.path.exists(icono):
                os.remove(icono)
            if os.path.exists(ruta_desktop):
                os.remove(ruta_desktop)
            return True
        except Exception as e:
            print(f"Error desinstalando AppImage: {e}")
            return False

    def esta_instalado(self, ruta_archivo):
        return os.path.exists(os.path.join(os.path.expanduser("~/Applications"), os.path.basename(ruta_archivo)))
