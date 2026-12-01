import platform
import shutil
import subprocess


# Nombre del paquete que aporta cada motor en cada gestor de paquetes.
# None = no está en los repositorios oficiales de esa familia.
_PAQUETES_MOTOR = {
    "flatpak": {"apt-get": "flatpak", "dnf": "flatpak", "zypper": "flatpak", "pacman": "flatpak"},
    "snap": {"apt-get": "snapd", "dnf": "snapd", "zypper": None, "pacman": None},
}


class SystemChecker:
    @staticmethod
    def gestor_paquetes():
        """Gestor de paquetes nativo del sistema: apt-get, dnf, zypper, pacman o None."""
        for gestor in ("apt-get", "dnf", "zypper", "pacman"):
            if shutil.which(gestor):
                return gestor
        return None

    @staticmethod
    def esta_instalado(motor):
        """¿Puede este sistema instalar el formato indicado?"""
        motor = motor.lower()
        if motor == "deb":
            return bool(shutil.which("dpkg") and shutil.which("apt-get"))
        if motor == "rpm":
            return bool(shutil.which("rpm") and (shutil.which("dnf") or shutil.which("zypper")))
        if motor == "flatpak":
            return shutil.which("flatpak") is not None
        if motor == "snap":
            return shutil.which("snap") is not None
        if motor == "appimage":
            return True
        return False

    @staticmethod
    def se_puede_activar(motor):
        """¿Se puede instalar el soporte de este motor desde los repos de la distro?"""
        gestor = SystemChecker.gestor_paquetes()
        return bool(gestor and _PAQUETES_MOTOR.get(motor, {}).get(gestor))

    @staticmethod
    def comando_activar(motor):
        """Comando (lista) para instalar el soporte de un motor con privilegios, o None."""
        gestor = SystemChecker.gestor_paquetes()
        paquete = _PAQUETES_MOTOR.get(motor, {}).get(gestor) if gestor else None
        if not paquete:
            return None
        if gestor == "apt-get":
            script = f"apt-get update && apt-get install -y {paquete}"
        elif gestor == "dnf":
            script = f"dnf install -y {paquete}"
        elif gestor == "zypper":
            script = f"zypper --non-interactive install {paquete}"
        else:  # pacman
            script = f"pacman -S --noconfirm --needed {paquete}"
        if motor == "snap":
            # snapd necesita su socket activo para poder usarse sin reiniciar
            script += " && systemctl enable --now snapd.socket"
        elif motor == "flatpak":
            # Sin Flathub, Flatpak no tiene de dónde descargar apps ni runtimes
            script += (" && flatpak remote-add --if-not-exists flathub "
                       "https://dl.flathub.org/repo/flathub.flatpakrepo")
        # Una sola petición de contraseña para todo el proceso
        return ["pkexec", "sh", "-c", script]

    @staticmethod
    def obtener_arquitectura_sistema():
        """x86_64, aarch64, i686…"""
        return platform.machine().lower()

    @staticmethod
    def obtener_arquitectura_archivo(ruta, motor):
        """Arquitectura que pide el instalador (o 'all' si no aplica)."""
        try:
            if motor == "deb":
                return subprocess.check_output(
                    ["dpkg-deb", "-f", ruta, "Architecture"], text=True, timeout=15
                ).strip().lower()
            if motor == "rpm":
                return subprocess.check_output(
                    ["rpm", "-qp", "--nosignature", "--qf", "%{ARCH}", ruta],
                    text=True, stderr=subprocess.DEVNULL, timeout=15,
                ).strip().lower()
            # Flatpak y Snap lo gestionan ellos; las AppImage casi siempre son x86_64
            return "all"
        except Exception:
            return "unknown"

    @staticmethod
    def es_compatible(arch_sistema, arch_archivo):
        """Compatibilidad entre la arquitectura del PC y la del paquete."""
        if arch_archivo in ("all", "any", "noarch", "unknown", ""):
            return True
        equivalentes = {
            "x86_64": {"amd64", "x86_64", "i386", "i486", "i586", "i686"},
            "aarch64": {"arm64", "aarch64"},
            "armv7l": {"armhf", "armv7hl", "armv7l"},
            "i686": {"i386", "i486", "i586", "i686"},
            "i386": {"i386", "i486", "i586", "i686"},
        }
        return arch_archivo in equivalentes.get(arch_sistema, {arch_sistema})
