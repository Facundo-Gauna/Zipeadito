#!/usr/bin/env python3
"""Instalador de Zipeadito para Linux, Windows y macOS.

Uso:  python3 instalar.py        (en Windows: doble clic en «Instalar en Windows.bat»)

Pregunta qué partes querés (núcleo siempre; interfaz gráfica e IA opcionales), muestra cada comando
antes de correrlo y no hace nada sin tu sí. Solo usa la biblioteca estándar de Python.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import sysconfig

AQUI = os.path.dirname(os.path.abspath(__file__))
PAQUETES = os.path.join(AQUI, "paquetes")
ES_WINDOWS = sys.platform == "win32"
ES_MAC = sys.platform == "darwin"


def preguntar(texto: str, defecto: bool = True) -> bool:
    op = "S/n" if defecto else "s/N"
    while True:
        try:
            r = input(f"{texto} [{op}]: ").strip().lower()
        except EOFError:
            print()
            return defecto
        if not r:
            return defecto
        if r[0] in "sy":
            return True
        if r[0] == "n":
            return False


def correr(cmd: list[str]) -> bool:
    print("\n  $ " + " ".join(cmd))
    if not preguntar("  ¿Lo corro?"):
        return False
    try:
        return subprocess.run(cmd).returncode == 0
    except OSError as e:
        print(f"  No pude correrlo: {e}")
        return False


def gestor_del_sistema() -> tuple[str, list[str]] | None:
    """(nombre, comando para instalar pipx)."""
    if ES_WINDOWS:
        return None  # en Windows, pipx va con pip --user
    if ES_MAC:
        return ("brew", ["brew", "install", "pipx"]) if shutil.which("brew") else None
    for nombre, cmd in (("pacman", ["sudo", "pacman", "-S", "--needed", "python-pipx"]),
                        ("apt-get", ["sudo", "apt-get", "install", "-y", "pipx"]),
                        ("dnf", ["sudo", "dnf", "install", "-y", "pipx"]),
                        ("zypper", ["sudo", "zypper", "install", "python3-pipx"])):
        if shutil.which(nombre):
            return nombre, cmd
    return None


def protegido() -> bool:
    return os.path.exists(os.path.join(sysconfig.get_path("stdlib"), "EXTERNALLY-MANAGED"))


def conseguir_pipx() -> list[str] | None:
    """Devuelve cómo llamar a pipx, instalándolo si hace falta (siempre preguntando)."""
    if shutil.which("pipx"):
        return [shutil.which("pipx")]
    print("\npipx instala programas de Python cada uno en su propio entorno, sin tocar el sistema.")
    g = gestor_del_sistema()
    if g:
        if correr(g[1]) and shutil.which("pipx"):
            return [shutil.which("pipx")]
    elif not protegido():
        if correr([sys.executable, "-m", "pip", "install", "--user", "pipx"]):
            subprocess.run([sys.executable, "-m", "pipx", "ensurepath"])
            return [sys.executable, "-m", "pipx"]
    return None


def instalado_en_pipx(pipx: list[str]) -> bool:
    """¿Ya hay un zipeadito instalado con pipx? (para reinstalarlo en vez de pisarlo con --force)."""
    try:
        r = subprocess.run(pipx + ["list", "--short"], capture_output=True, text=True)
    except OSError:
        return False
    return any(l.split()[:1] == ["zipeadito"] for l in r.stdout.splitlines())


def comandos_pipx(pipx: list[str], python: str, nucleo: str, gui: list[str], ia: list[str],
                  ya_instalado: bool) -> list[list[str]]:
    """Los comandos de pipx, en orden. Si ya estaba instalado se reemplaza con --force, sin
    desinstalar antes: si algo falla, la instalación anterior sigue andando. pipx ignora --python
    con --force (se queda con el Python del entorno existente), así que ahí no se pasa.
    La ventana y la IA se agregan con --pip-args=--no-deps: piden `zipeadito`, que está en el
    entorno pero no en PyPI, y el resolvedor de pipx (uv) no lo encuentra y falla."""
    # --system-site-packages: así ve Tkinter y lo que instale el sistema (python-pillow, etc.)
    if ya_instalado:
        cmds = [pipx + ["install", "--force", "--system-site-packages", nucleo]]
    else:
        # --python: el mismo Python con el que abriste el instalador (el que tiene Tkinter)
        cmds = [pipx + ["install", "--python", python, "--system-site-packages", nucleo]]
    forzar = ["--force"] if ya_instalado else []
    # --include-apps solo para la ventana: pipx falla si el paquete no trae comandos (la IA).
    if gui:
        cmds.append(pipx + ["inject", *forzar, "--include-apps", "--pip-args=--no-deps", "zipeadito", *gui])
    if ia:
        cmds.append(pipx + ["inject", *forzar, "--pip-args=--no-deps", "zipeadito", *ia])
    return cmds


def instalar_con_pipx(pipx: list[str], nucleo: str, gui: list[str], ia: list[str]) -> bool:
    cmds = comandos_pipx(pipx, sys.executable, nucleo, gui, ia, instalado_en_pipx(pipx))
    for cmd in cmds:
        if not correr(cmd):
            return False
        if cmd[len(pipx)] == "install":
            # que la pestaña Dependencias sepa de dónde agregar la interfaz o la IA más adelante
            anotar_paquetes()
    subprocess.run(pipx + ["ensurepath"], capture_output=True)
    return True


def anotar_paquetes() -> None:
    sys.path.insert(0, os.path.join(PAQUETES, "zipeadito"))
    from zipeadito import dependencias
    dependencias.anotar_carpeta_paquetes(PAQUETES)


def main() -> int:
    print("Instalador de zipeadito\n")
    if sys.version_info < (3, 12):
        print(f"zipeadito necesita Python 3.12 o más nuevo (tenés {sys.version.split()[0]}).")
        print("Bajalo de python.org (Windows/Mac) o con el gestor de tu distribución.")
        return 1
    if not os.path.isfile(os.path.join(PAQUETES, "zipeadito", "pyproject.toml")):
        print("No encuentro la carpeta «paquetes» al lado de este archivo. Descomprimí el zip completo.")
        return 1

    partes = [os.path.join(PAQUETES, "zipeadito")]
    gui = preguntar("¿Instalo la interfaz gráfica (ventana)?")
    ia = preguntar("¿Instalo los conectores de IA (opcional; todo funciona sin IA)?", False)
    extras = []
    if gui:
        extras.append(os.path.join(PAQUETES, "zipeadito-gui"))
    if ia:
        extras.append(os.path.join(PAQUETES, "zipeadito-ia"))
    gui_extra = [e for e in extras if e.endswith("zipeadito-gui")]
    ia_extra = [e for e in extras if e.endswith("zipeadito-ia")]

    pipx = conseguir_pipx()
    ok = False
    if pipx:
        ok = instalar_con_pipx(pipx, partes[0], gui_extra, ia_extra)
    elif not protegido():
        ok = correr([sys.executable, "-m", "pip", "install", "--user", *partes, *extras])
    else:
        print("\nTu Python no deja instalar con pip y no pude conseguir pipx.")
        print("Instalá pipx con el gestor de tu sistema y volvé a correr este instalador.")
        return 1
    if not ok:
        print("\nNo se instaló. No cambié nada más.")
        return 1

    anotar_paquetes()

    print("\nListo. Ahora reviso qué programas faltan (7-Zip, rclone, zstd…).", flush=True)
    exe = shutil.which("zipeadito") or os.path.expanduser(
        "~/.local/bin/zipeadito" + (".exe" if ES_WINDOWS else ""))
    if os.path.exists(exe):
        subprocess.run([exe, "dependencias", "--instalar"])
    else:
        print("Abrí una terminal nueva y corré:  zipeadito dependencias --instalar")
    print("\nPara abrir la ventana:  zipeadito-gui   (o «zipeadito gui»)")
    if ES_WINDOWS or ES_MAC:
        print("Si dice que no encuentra el comando, cerrá la terminal y abrí una nueva.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nCancelado.")
        sys.exit(130)
