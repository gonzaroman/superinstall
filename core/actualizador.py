"""
Actualizaciones de SuperInstall desde las Releases de GitHub.

- Consulta la última Release (sin bloquear la interfaz; si no hay red, no pasa nada).
- Descarga el archivo adecuado según cómo se instaló SuperInstall y verifica su SHA-256.
- Devuelve el comando (con pkexec) que instala la actualización.

Para desactivar la comprobación:  SUPERINSTALL_SIN_ACTUALIZAR=1
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request

REPO = "gonzaroman/superinstall"
API_ULTIMA = f"https://api.github.com/repos/{REPO}/releases/latest"
AGENTE = "SuperInstall-actualizador"
CARPETA_APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def version_tupla(texto):
    """'v1.10.2' -> (1, 10, 2). Así 1.10 es mayor que 1.9 (una comparación de texto fallaría)."""
    numeros = [int(n) for n in re.findall(r"\d+", texto or "")][:4]
    return tuple(numeros + [0] * (3 - len(numeros)))


def comprobacion_desactivada():
    return os.environ.get("SUPERINSTALL_SIN_ACTUALIZAR", "").strip() not in ("", "0")


def _pedir(url, timeout):
    req = urllib.request.Request(url, headers={"User-Agent": AGENTE, "Accept": "application/vnd.github+json"})
    return urllib.request.urlopen(req, timeout=timeout)


def consultar(version_actual, timeout=8, forzar=False):
    """
    Consulta la última Release. Devuelve (estado, info):
      ('nueva', dict) · ('al_dia', None) · ('error', None) · ('desactivada', None)
    forzar=True ignora SUPERINSTALL_SIN_ACTUALIZAR (comprobación pedida por el usuario).
    """
    if (comprobacion_desactivada() and not forzar) or not version_actual:
        return "desactivada", None
    try:
        with _pedir(API_ULTIMA, timeout) as r:
            release = json.load(r)
    except Exception as e:
        print(f"No se pudo comprobar si hay actualizaciones: {e}")
        return "error", None
    etiqueta = release.get("tag_name", "")
    if release.get("draft") or release.get("prerelease") or version_tupla(etiqueta) <= version_tupla(version_actual):
        return "al_dia", None
    return "nueva", {
        "version": etiqueta.lstrip("vV"),
        "etiqueta": etiqueta,
        "notas": release.get("body") or "",
        "url": release.get("html_url") or f"https://github.com/{REPO}/releases",
        "assets": [{"nombre": a.get("name", ""), "url": a.get("browser_download_url", ""),
                    "digest": a.get("digest") or "", "tam": a.get("size", 0)}
                   for a in release.get("assets", [])],
    }


def buscar_actualizacion(version_actual, timeout=8):
    """Datos de la última Release si es más nueva que la instalada; None en cualquier otro caso."""
    return consultar(version_actual, timeout)[1]


def modo_instalacion():
    """Cómo está instalado SuperInstall: 'deb', 'rpm', 'script' (install.sh) o 'fuente' (código)."""
    principal = os.path.join(CARPETA_APP, "main.py")
    if shutil.which("dpkg-query"):
        if subprocess.run(["dpkg-query", "-S", principal], capture_output=True).returncode == 0:
            return "deb"
    if shutil.which("rpm"):
        if subprocess.run(["rpm", "-qf", principal], capture_output=True).returncode == 0:
            return "rpm"
    if CARPETA_APP.startswith("/usr/local/share/superinstall"):
        return "script"
    return "fuente"


def _asset_para(info, modo):
    finales = {"deb": ("_all.deb",), "rpm": (".noarch.rpm", ".rpm")}.get(modo, ())
    for final in finales:
        for asset in info["assets"]:
            if asset["nombre"].endswith(final):
                return asset
    return None


def se_puede_actualizar(info, modo):
    """¿Hay forma automática de instalar esta Release con el modo de instalación actual?"""
    if modo == "script":
        return True  # Se usa el código fuente de la etiqueta
    if modo in ("deb", "rpm"):
        return _asset_para(info, modo) is not None
    return False


def _descargar(url, destino, al_progresar, digest=""):
    with _pedir(url, 30) as r, open(destino, "wb") as salida:
        total = int(r.headers.get("Content-Length") or 0)
        hecho, sha = 0, hashlib.sha256()
        while True:
            bloque = r.read(64 * 1024)
            if not bloque:
                break
            salida.write(bloque)
            sha.update(bloque)
            hecho += len(bloque)
            if total and al_progresar:
                al_progresar(min(99, hecho * 100 // total))
    # GitHub publica "sha256:<hex>" de cada archivo de la Release: si no coincide, se descarta
    if digest.startswith("sha256:") and sha.hexdigest() != digest.split(":", 1)[1].lower():
        os.remove(destino)
        raise ValueError("La descarga no coincide con la huella SHA-256 publicada en GitHub.")


def preparar(info, modo, al_progresar=None):
    """Descarga la actualización y devuelve el comando (lista) que la instala con pkexec."""
    carpeta = tempfile.mkdtemp(prefix="superinstall-actualizacion-")

    if modo in ("deb", "rpm"):
        asset = _asset_para(info, modo)
        if not asset:
            raise RuntimeError("Esta versión no incluye un paquete para tu sistema.")
        archivo = os.path.join(carpeta, os.path.basename(asset["nombre"]))
        _descargar(asset["url"], archivo, al_progresar, asset["digest"])
        if modo == "deb":
            return ["pkexec", "apt-get", "install", "-y", archivo]
        gestor = "dnf" if shutil.which("dnf") else "zypper"
        if gestor == "dnf":
            return ["pkexec", "dnf", "install", "-y", archivo]
        return ["pkexec", "zypper", "--non-interactive", "install", "--allow-unsigned-rpm", archivo]

    if modo == "script":
        archivo = os.path.join(carpeta, "codigo.tar.gz")
        _descargar(f"https://codeload.github.com/{REPO}/tar.gz/refs/tags/{info['etiqueta']}", archivo, al_progresar)
        destino = os.path.join(carpeta, "codigo")
        os.makedirs(destino)
        with tarfile.open(archivo) as tar:
            if hasattr(tarfile, "data_filter"):
                tar.extractall(destino, filter="data")  # Impide rutas peligrosas dentro del archivo
            else:
                for miembro in tar.getmembers():
                    if miembro.name.startswith("/") or ".." in miembro.name.split("/"):
                        raise ValueError("Archivo de actualización no válido.")
                tar.extractall(destino)
        raiz = next((os.path.join(destino, d) for d in os.listdir(destino)
                     if os.path.isfile(os.path.join(destino, d, "install.sh"))), None)
        if not raiz:
            raise RuntimeError("La versión descargada no contiene install.sh.")
        return ["pkexec", "sh", os.path.join(raiz, "install.sh")]

    raise RuntimeError("Actualiza el código fuente con: git pull")


def comando_reinicio():
    """Cómo volver a abrir SuperInstall tras actualizar."""
    lanzador = shutil.which("superinstall")
    if lanzador:
        return [lanzador]
    import sys
    return [sys.executable, os.path.join(CARPETA_APP, "main.py")]
