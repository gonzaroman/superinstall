import subprocess
import os
from .base import BaseManager

class SnapManager(BaseManager):
    def __init__(self, comunicador, lang):
        super().__init__(comunicador, lang)

    def obtener_datos(self, ruta_archivo):
        base = os.path.basename(ruta_archivo).replace(".snap", "")
        nombre = base.split('_')[0].split('-')[0]
        peso = self.obtener_tamano_archivo(ruta_archivo)
        
        txt_tipo = self.lang.get("type_snap", "Snap App")
        txt_estado = self.lang.get("ready_to_install", "ready to install")
        
        return nombre.capitalize(), f"{txt_tipo} • {peso} • {txt_estado}"

    def esta_instalado(self, app_id):
        try:
            res = subprocess.run(["snap", "list", app_id], capture_output=True)
            return res.returncode == 0
        except: return False

    def instalar(self, ruta_archivo):
        comando = ["pkexec", "snap", "install", "--dangerous", os.path.abspath(ruta_archivo)]
        
        patron_snap = r"(\d+)%"
        
        exito = self.ejecutar_comando_con_progreso(comando, patron_snap)
        
        self.emitir_resultado(exito)

    def buscar_icono(self, ruta_archivo):
        self.comunicador.icono_listo.emit("")

    def listar_instalados(self):
        apps = []
        ruta_iconos_sistema = "/var/lib/snapd/desktop/icons/"
        
        try:
            res = subprocess.run(["snap", "list"], capture_output=True, text=True)
            if res.returncode == 0:
                lineas = res.stdout.strip().split('\n')[1:]
                for line in lineas:
                    parts = line.split()
                    if not parts: continue
                    snap_id = parts[0]
                    
                    if (snap_id in ("bare", "snapd", "gtk-common-themes", "firmware-updater")
                            or snap_id.startswith(("core", "gnome-", "kde-frameworks", "mesa-"))):
                        continue

                    ruta_icono_final = "preferences-desktop-apps"
                    encontrado = False

                    posibles_internos = [
                        f"/snap/{snap_id}/current/meta/gui/icon.png",
                        f"/snap/{snap_id}/current/meta/gui/icon.svg"
                    ]
                    for p in posibles_internos:
                        if os.path.exists(p):
                            ruta_icono_final = p
                            encontrado = True
                            break

                    if not encontrado and os.path.exists(ruta_iconos_sistema):
                        for f in os.listdir(ruta_iconos_sistema):
                            if f.startswith(snap_id) and (f.endswith(".png") or f.endswith(".svg")):
                                ruta_icono_final = os.path.join(ruta_iconos_sistema, f)
                                encontrado = True
                                break
                    
                    apps.append({
                        "nombre": snap_id.capitalize(),
                        "id": snap_id,
                        "icono": ruta_icono_final
                    })
        except Exception as e:
            print(f"Snap error: {e}")
        return apps

    def desinstalar(self, app_id):
        self.motivo = "delete_error"
        try:
            print(f"Running: pkexec snap remove {app_id}")
            res = subprocess.run(
                ["pkexec", "snap", "remove", app_id], 
                capture_output=True, 
                text=True
            )
            
            if res.returncode == 0:
                print(f"Snap {app_id} removed.")
                return True
            else:
                print(f"Error removing Snap: {res.stderr}")
                return False
        except Exception as e:
            print(f"SnapManager exception: {e}")
            return False