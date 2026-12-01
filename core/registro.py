"""
Registro de los paquetes .deb/.rpm instalados con SuperInstall.

Muchos paquetes (herramientas de terminal, drivers…) no tienen entrada en el menú, así que
no aparecerían en "Gestionar". Los apuntamos aquí para poder verlos y quitarlos después.
Archivo: ~/.local/share/superinstall/instalados.json
"""
import glob
import gzip
import json
import os
import re
import shutil
import subprocess
import time

CARPETA = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "superinstall")
ARCHIVO = os.path.join(CARPETA, "instalados.json")
CARPETA_ICONOS = os.path.join(CARPETA, "iconos")

# Así lanza SuperInstall apt-get: nos sirve para reconocer instalaciones antiguas en el historial
_FIRMA_APT = "apt-get install -y -o Dpkg::Progress-Fancy=1 /"


def _leer():
    try:
        with open(ARCHIVO, encoding="utf-8") as f:
            datos = json.load(f)
        if isinstance(datos, dict) and isinstance(datos.get("paquetes"), dict):
            return datos
    except (OSError, ValueError):
        pass
    return {"version": 1, "historial_importado": False, "paquetes": {}}


def _guardar(datos):
    os.makedirs(CARPETA, exist_ok=True)
    temporal = ARCHIVO + ".tmp"
    with open(temporal, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=2)
    os.replace(temporal, ARCHIVO)  # Escritura atómica: nunca queda un JSON a medias


def _clave(formato, paquete):
    return f"{formato}:{paquete}"


def registrar(formato, paquete, icono=None):
    """Apunta un paquete recién instalado (formato: 'deb' o 'rpm')."""
    if not paquete:
        return
    datos = _leer()
    entrada = {"formato": formato, "paquete": paquete, "fecha": time.strftime("%Y-%m-%d %H:%M")}
    if icono and os.path.isfile(icono):
        try:
            os.makedirs(CARPETA_ICONOS, exist_ok=True)
            destino = os.path.join(CARPETA_ICONOS, paquete + os.path.splitext(icono)[1])
            shutil.copy2(icono, destino)
            entrada["icono"] = destino
        except OSError:
            pass
    datos["paquetes"][_clave(formato, paquete)] = entrada
    _guardar(datos)


def olvidar(formato, paquete):
    datos = _leer()
    entrada = datos["paquetes"].pop(_clave(formato, paquete), None)
    if entrada:
        if entrada.get("icono"):
            try:
                os.remove(entrada["icono"])
            except OSError:
                pass
        _guardar(datos)


def _importar_historial_apt(datos):
    """Una sola vez: recupera los .deb que SuperInstall instaló antes de existir este registro."""
    if datos.get("historial_importado") or not shutil.which("dpkg"):
        return False
    encontrados = []
    for ruta in sorted(glob.glob("/var/log/apt/history.log*")):
        try:
            abrir = gzip.open if ruta.endswith(".gz") else open
            with abrir(ruta, "rt", encoding="utf-8", errors="ignore") as f:
                bloque_superinstall = False
                for linea in f:
                    if linea.startswith("Start-Date:"):
                        bloque_superinstall = False
                    elif linea.startswith("Commandline:"):
                        bloque_superinstall = _FIRMA_APT in linea
                    elif bloque_superinstall and linea.startswith(("Install:", "Reinstall:", "Upgrade:")):
                        # "Install: dep:amd64 (1.0, automatic), app:amd64 (2.0)" -> solo lo no automático
                        for item in re.split(r"\),\s*", linea.split(":", 1)[1]):
                            if "automatic" in item:
                                continue
                            nombre = item.strip().split(" ")[0].split(":")[0]
                            if nombre:
                                encontrados.append(nombre)
        except OSError:
            continue
    for nombre in encontrados:
        datos["paquetes"].setdefault(_clave("deb", nombre),
                                     {"formato": "deb", "paquete": nombre, "fecha": "", "importado": True})
    datos["historial_importado"] = True
    return True


def _instalado(formato, paquete):
    try:
        if formato == "deb":
            r = subprocess.run(["dpkg-query", "-W", "-f", "${Status}", paquete], capture_output=True, text=True)
            return r.returncode == 0 and r.stdout.strip().endswith(" installed")
        if formato == "rpm":
            return subprocess.run(["rpm", "-q", paquete], capture_output=True).returncode == 0
    except FileNotFoundError:
        pass
    return False


def _tiene_entrada_en_menu(formato, paquete):
    """¿El paquete trae un .desktop visible? Entonces ya sale en la lista por su acceso."""
    try:
        if formato == "deb":
            archivos = subprocess.run(["dpkg-query", "-L", paquete], capture_output=True, text=True).stdout
        else:
            archivos = subprocess.run(["rpm", "-ql", paquete], capture_output=True, text=True).stdout
    except FileNotFoundError:
        return False
    for ruta in archivos.splitlines():
        if "/applications/" in ruta and ruta.endswith(".desktop") and os.path.isfile(ruta):
            try:
                with open(ruta, errors="ignore") as f:
                    contenido = f.read()
                if "NoDisplay=true" not in contenido and "Hidden=true" not in contenido:
                    return True
            except OSError:
                continue
    return False


def _resumen(formato, paquete):
    try:
        if formato == "deb":
            cmd = ["dpkg-query", "-W", "-f", "${binary:Summary}", paquete]
        else:
            cmd = ["rpm", "-q", "--qf", "%{SUMMARY}", paquete]
        return subprocess.run(cmd, capture_output=True, text=True).stdout.strip()
    except FileNotFoundError:
        return ""


def paquetes_sin_menu():
    """
    Paquetes instalados con SuperInstall que siguen instalados y no tienen entrada en el menú.
    Devuelve dicts {formato, paquete, nombre, resumen, icono}. Limpia los que ya no existen.
    """
    datos = _leer()
    cambios = _importar_historial_apt(datos)
    resultado = []
    for clave, entrada in list(datos["paquetes"].items()):
        formato, paquete = entrada.get("formato"), entrada.get("paquete")
        if not _instalado(formato, paquete):
            del datos["paquetes"][clave]  # Se quitó por otro camino (terminal, centro de software…)
            cambios = True
            continue
        if _tiene_entrada_en_menu(formato, paquete):
            continue
        resultado.append({
            "formato": formato,
            "paquete": paquete,
            "nombre": paquete,
            "resumen": _resumen(formato, paquete),
            "icono": entrada.get("icono") or "utilities-terminal",
        })
    if cambios:
        try:
            _guardar(datos)
        except OSError:
            pass
    return resultado
