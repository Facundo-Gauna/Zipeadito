"""Qué necesita Zipeadito en esta compu, qué falta y cómo instalarlo con el gestor de paquetes
de cada sistema (pacman, apt, dnf, zypper, winget o Homebrew).

Nunca instala nada por su cuenta: arma los comandos, se los muestra a quien lo usa y los corre
solo si dice que sí. Si algo no se puede instalar desde acá, dice qué hace falta.
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import sysconfig
from dataclasses import dataclass, field
from typing import Callable

from zipeadito import plataforma
from zipeadito.util import hay

GRUPOS = {
    "base": "Para comprimir y subir",
    "interfaz": "Interfaz gráfica",
    "ia": "IA (opcional)",
    "extra": "Extras",
}

# Gestores de paquetes, en orden de preferencia, y si piden permisos de administrador.
GESTORES = {
    "Linux": [("pacman", True), ("apt-get", True), ("dnf", True), ("zypper", True)],
    "Windows": [("winget", False)],
    "macOS": [("brew", False)],
}
NOMBRE_GESTOR = {"pacman": "pacman (Arch)", "apt-get": "apt (Ubuntu/Debian)", "dnf": "dnf (Fedora)",
                 "zypper": "zypper (openSUSE)", "winget": "winget", "brew": "Homebrew"}
COMO_CONSEGUIR_GESTOR = {
    "Windows": "winget viene con «Instalador de aplicación» de la Microsoft Store (Windows 10 y 11).",
    "macOS": "Instalá Homebrew siguiendo las instrucciones de brew.sh y volvé a abrir Zipeadito.",
    "Linux": "No reconocí tu gestor de paquetes. Instalá lo que falta con el de tu distribución.",
}


@dataclass
class Requisito:
    clave: str
    nombre: str
    para: str
    grupo: str
    presente: Callable[[], bool]
    paquetes: dict[str, str] = field(default_factory=dict)  # gestor -> paquete (o ids de winget)
    pip: str | None = None          # paquete de Python (se instala en el Python de Zipeadito)
    componente: str | None = None   # paquete propio: zipeadito-gui, zipeadito-ia
    nota: str = ""                  # qué hacer si no se puede instalar desde acá

    @property
    def instalado(self) -> bool:
        try:
            return bool(self.presente())
        except Exception:
            return False


def _modulo(nombre: str) -> Callable[[], bool]:
    def f():
        importlib.invalidate_caches()
        return importlib.util.find_spec(nombre) is not None
    return f


def _programa(nombre: str) -> Callable[[], bool]:
    return lambda: hay(nombre) is not None


def _zstd() -> bool:
    from zipeadito import archivado
    archivado._tar_zstd_cli.cache_clear()
    return archivado.zstd_disponible()


def gestor() -> str | None:
    for nombre, _ in GESTORES.get(plataforma.NOMBRE_SO, []):
        if hay(nombre):
            return nombre
    return None


def en_entorno_propio() -> bool:
    """True si Zipeadito corre en un entorno virtual (pipx o venv): ahí pip instala sin tocar el sistema."""
    return sys.prefix != sys.base_prefix


def python_del_sistema_protegido() -> bool:
    """PEP 668: Arch, Debian, Homebrew… no dejan usar pip sobre el Python del sistema."""
    return os.path.exists(os.path.join(sysconfig.get_path("stdlib"), "EXTERNALLY-MANAGED"))


def carpeta_paquetes() -> str | None:
    """Dónde están los paquetes de Zipeadito (para agregar la interfaz o la IA después).
    La anota el instalador; si Zipeadito corre desde la carpeta descargada, la encuentra solo."""
    candidatos = [os.environ.get("ZIPEADITO_PAQUETES", "")]
    try:
        with open(os.path.join(plataforma.carpeta_estado(), "paquetes.txt"), encoding="utf-8") as f:
            candidatos.append(f.read().strip())
    except OSError:
        pass
    aca = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # .../paquetes
    candidatos.append(aca)
    for c in candidatos:
        if c and os.path.isfile(os.path.join(c, "zipeadito", "pyproject.toml")):
            return c
    return None


def anotar_carpeta_paquetes(ruta: str) -> None:
    os.makedirs(plataforma.carpeta_estado(), exist_ok=True)
    with open(os.path.join(plataforma.carpeta_estado(), "paquetes.txt"), "w", encoding="utf-8") as f:
        f.write(os.path.abspath(ruta))


def requisitos() -> list[Requisito]:
    so = plataforma.NOMBRE_SO
    v = f"{sys.version_info.major}.{sys.version_info.minor}"
    r = [
        Requisito("zstd", "zstd", "el formato .tar.zst, el más rápido (sin él se usa .tar.xz)", "base", _zstd,
                  {"pacman": "zstd", "apt-get": "zstd", "dnf": "zstd", "zypper": "zstd", "brew": "zstd"},
                  nota="En Windows alcanza con Python 3.14 o más nuevo (trae zstd)."),
        Requisito("7z", "7-Zip", "archivos .7z, cómodos de abrir en Windows", "base", _programa("7z"),
                  {"pacman": "7zip", "apt-get": "p7zip-full", "dnf": "p7zip p7zip-plugins",
                   "zypper": "p7zip-full", "winget": "7zip.7zip", "brew": "sevenzip"}),
        Requisito("rclone", "rclone", "subir y bajar de Google Drive", "base", _programa("rclone"),
                  {"pacman": "rclone", "apt-get": "rclone", "dnf": "rclone", "zypper": "rclone",
                   "winget": "Rclone.Rclone", "brew": "rclone"}),
        Requisito("git", "git", "avisar de cambios sin subir antes de comprimir o borrar", "base", _programa("git"),
                  {"pacman": "git", "apt-get": "git", "dnf": "git", "zypper": "git", "winget": "Git.Git",
                   "brew": "git"}),
        Requisito("ffmpeg", "ffmpeg", "achicar videos y pasar audio a FLAC", "extra", _programa("ffmpeg"),
                  {"pacman": "ffmpeg", "apt-get": "ffmpeg", "dnf": "ffmpeg-free", "zypper": "ffmpeg",
                   "winget": "Gyan.FFmpeg", "brew": "ffmpeg"}),
        Requisito("pillow", "Pillow", "achicar fotos", "extra", _modulo("PIL"),
                  {"pacman": "python-pillow", "apt-get": "python3-pil", "dnf": "python3-pillow",
                   "zypper": "python3-Pillow"}, pip="Pillow"),
        Requisito("tk", "Tkinter", "dibujar la interfaz gráfica", "interfaz", _modulo("tkinter"),
                  {"pacman": "tk", "apt-get": "python3-tk", "dnf": "python3-tkinter", "zypper": "python3-tk",
                   "brew": f"python-tk@{v}"},
                  nota="En Windows viene con Python: reinstalalo desde python.org dejando marcado «tcl/tk»."),
        Requisito("gui", "zipeadito-gui", "la interfaz gráfica de Zipeadito", "interfaz", _modulo("zipeadito_gui"),
                  componente="zipeadito-gui"),
        Requisito("ia", "zipeadito-ia", "conectar un modelo para clasificar y reorganizar por contenido", "ia",
                  _modulo("zipeadito_ia"), componente="zipeadito-ia"),
        Requisito("anthropic", "SDK de Anthropic", "usar Claude por la API (tiene costo por uso)", "ia",
                  _modulo("anthropic"), pip="anthropic"),
        Requisito("keyring", "keyring", "guardar la clave de la IA en el llavero del sistema", "ia",
                  _modulo("keyring"), {"pacman": "python-keyring", "apt-get": "python3-keyring",
                                       "dnf": "python3-keyring", "zypper": "python3-keyring"}, pip="keyring"),
        Requisito("ollama", "Ollama", "IA local: nada sale de tu compu", "ia", _programa("ollama"),
                  {"pacman": "ollama", "winget": "Ollama.Ollama", "brew": "ollama"},
                  nota="En Linux sin pacman, seguí las instrucciones de ollama.com."),
    ]
    if so == "Linux":
        r.append(Requisito("notify", "notify-send", "la notificación del aviso de disco", "extra",
                           _programa("notify-send"), {"pacman": "libnotify", "apt-get": "libnotify-bin",
                                                       "dnf": "libnotify", "zypper": "libnotify-tools"}))
        if hay("pacman"):
            r.append(Requisito("paccache", "paccache", "limpiar la caché de pacman dejando la última versión",
                               "extra", _programa("paccache"), {"pacman": "pacman-contrib"}))
    else:
        r.append(Requisito("send2trash", "Send2Trash", "mandar a la papelera del sistema", "extra",
                           _modulo("send2trash"), pip="Send2Trash"))
    return r


def faltan(grupos: set[str] | None = None) -> list[Requisito]:
    return [r for r in requisitos() if not r.instalado and (grupos is None or r.grupo in grupos)]


# --- planes de instalación -------------------------------------------------------------

@dataclass
class Paso:
    comando: list[str]
    que: list[str]           # nombres de lo que instala
    admin: bool = False      # pide contraseña de administrador
    aviso: str = ""          # algo que hay que saber antes de decir que sí


def _con_admin(cmd: list[str], tiene_terminal: bool) -> list[str] | None:
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        return cmd
    if tiene_terminal and hay("sudo"):
        return ["sudo", *cmd]
    if hay("pkexec"):
        return ["pkexec", *cmd]     # ventanita gráfica para la contraseña
    return None


def en_pipx() -> bool:
    return "pipx" in sys.prefix.replace("\\", "/").split("/")


def _banderas_inject(apps: bool) -> list[str]:
    """Para agregar zipeadito-gui/ia a una instalación con pipx. --no-deps: esos paquetes piden
    `zipeadito`, que ya está en el entorno pero no en PyPI, y el resolvedor de pipx (uv) no lo
    encuentra. --force: pisa una versión vieja."""
    return ["--force", *(["--include-apps"] if apps else []), "--pip-args=--no-deps"]


def _pip(paquetes: list[str], apps: bool = False, componente: bool = False) -> list[str] | None:
    if en_pipx() and hay("pipx"):
        if componente:
            return [hay("pipx"), "inject", *_banderas_inject(apps), "zipeadito", *paquetes]
        return [hay("pipx"), "inject", *(["--include-apps"] if apps else []), "zipeadito", *paquetes]
    if en_entorno_propio():
        return [sys.executable, "-m", "pip", "install", *paquetes]
    if python_del_sistema_protegido():
        return None
    return [sys.executable, "-m", "pip", "install", "--user", *paquetes]


def plan(reqs: list[Requisito], tiene_terminal: bool | None = None) -> tuple[list[Paso], list[tuple[Requisito, str]]]:
    """(pasos a correr, [(requisito, por qué no se puede instalar desde acá)])."""
    if tiene_terminal is None:
        tiene_terminal = bool(getattr(sys.stdin, "isatty", lambda: False)())
    g = gestor()
    admin = dict(GESTORES.get(plataforma.NOMBRE_SO, [])).get(g, False)
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        admin = False               # ya es administrador: no hay contraseña que pedir
    sistema: list[tuple[Requisito, str]] = []
    pip: list[Requisito] = []
    componentes: list[Requisito] = []
    no: list[tuple[Requisito, str]] = []
    for r in reqs:
        if plataforma.EMPAQUETADO and (r.componente or r.pip or r.clave == "tk"):
            # La app sin Python ya trae sus partes de Python; no hay pip para agregar otras.
            no.append((r, "La app no lo trae. Para usarlo, instalá la versión de Python de Zipeadito "
                          "(el instalador del zip)."))
            continue
        if r.componente:
            componentes.append(r)
        elif r.pip and (en_entorno_propio() or not (g and g in r.paquetes)):
            pip.append(r)               # en un entorno propio, pip; si no, mejor el paquete del sistema
        elif g and g in r.paquetes:
            sistema.append((r, r.paquetes[g]))
        elif not g:
            no.append((r, COMO_CONSEGUIR_GESTOR.get(plataforma.NOMBRE_SO, "")))
        else:
            no.append((r, r.nota or f"No está en {NOMBRE_GESTOR.get(g, g)}."))
    pasos: list[Paso] = []
    if sistema:
        if g == "winget":
            for r, ident in sistema:
                pasos.append(Paso(["winget", "install", "--id", ident, "-e", "--source", "winget",
                                   "--accept-package-agreements", "--accept-source-agreements"], [r.nombre],
                                  aviso="winget acepta las condiciones de uso del programa y de la tienda de winget."))
        else:
            nombres = [p for _, pk in sistema for p in pk.split()]
            # Ya confirmaste en Zipeadito, y la salida se muestra sin teclado: no hay segunda pregunta.
            base = {"pacman": ["pacman", "-S", "--needed", "--noconfirm"],
                    "apt-get": ["apt-get", "install", "-y"], "dnf": ["dnf", "install", "-y"],
                    "zypper": ["zypper", "--non-interactive", "install"], "brew": ["brew", "install"]}[g]
            cmd = base + nombres
            if admin:
                cmd = _con_admin(cmd, tiene_terminal)
            if cmd is None:
                no += [(r, "Necesita permisos de administrador: abrí una terminal y corré "
                           f"`sudo {' '.join(base + nombres)}`") for r, _ in sistema]
            else:
                pasos.append(Paso(cmd, [r.nombre for r, _ in sistema], admin=admin))
    if pip:
        cmd = _pip([r.pip for r in pip])
        if cmd:
            pasos.append(Paso(cmd, [r.nombre for r in pip]))
        else:
            no += [(r, f"Tu Python no deja instalar paquetes con pip. Instalá Zipeadito con el instalador "
                       f"(usa pipx) o corré: pipx inject zipeadito {r.pip}") for r in pip]
    if componentes:
        carpeta = carpeta_paquetes()
        # pipx inject --include-apps falla con un paquete que no trae comandos (zipeadito-ia),
        # así que la ventana (que sí trae zipeadito-gui) va aparte.
        for con_apps in (True, False):
            grupo = [r for r in componentes if (r.componente == "zipeadito-gui") == con_apps]
            if not grupo:
                continue
            rutas = [os.path.join(carpeta, r.componente) for r in grupo] if carpeta else []
            cmd = _pip(rutas, apps=con_apps, componente=True) if carpeta else None
            if cmd:
                pasos.append(Paso(cmd, [r.nombre for r in grupo]))
            else:
                banderas = ["pipx", "inject", *_banderas_inject(con_apps), "zipeadito", *rutas]
                como = (" ".join(banderas) if carpeta
                        else "volvé a correr el instalador (instalar.py) desde la carpeta de Zipeadito")
                no += [(r, f"Corré: {como}") for r in grupo]
    return pasos, no


def describir(pasos: list[Paso]) -> str:
    lineas = []
    for p in pasos:
        lineas.append(f"• {', '.join(p.que)}" + ("  (pide tu contraseña)" if p.admin else ""))
        lineas.append("    " + " ".join(p.comando))
        if p.aviso:
            lineas.append("    " + p.aviso)
    return "\n".join(lineas)


def ejecutar(pasos: list[Paso], salida=print) -> list[tuple[Paso, bool]]:
    """Corre los pasos mostrando lo que van diciendo. Devuelve (paso, salió bien)."""
    resultados = []
    for p in pasos:
        salida(f"\n$ {' '.join(p.comando)}\n")
        try:
            proc = subprocess.Popen(p.comando, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    stdin=subprocess.DEVNULL, text=True, errors="replace")
            with proc.stdout:
                for linea in proc.stdout:
                    salida(linea)
            ok = proc.wait() == 0
        except OSError as e:
            salida(f"No pude correrlo: {e}\n")
            ok = False
        salida(("Listo: " if ok else "Falló: ") + ", ".join(p.que) + "\n")
        resultados.append((p, ok))
    importlib.invalidate_caches()
    return resultados
