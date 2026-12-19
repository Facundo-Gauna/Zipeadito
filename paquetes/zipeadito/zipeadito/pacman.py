"""Paquetes de pacman (Arch): huérfanos, tamaños, lista, .pacnew y desinstalación."""
from __future__ import annotations

import os
import subprocess

from zipeadito.config import registrar
from zipeadito.util import Preguntas, correr_mostrando, hay



def disponible() -> bool:
    return bool(hay("pacman"))


def _salida(cmd: list[str]) -> str:
    """Salida de un programa (con LC_ALL=C para que el formato no cambie con el idioma). "" si falla."""
    prog = hay(cmd[0])
    if not prog:
        return ""
    try:
        r = subprocess.run([prog, *cmd[1:]], capture_output=True, text=True, timeout=120,
                           env={**os.environ, "LC_ALL": "C"})
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return r.stdout if r.returncode == 0 else ""


def orfanos() -> list[str]:
    """Dependencias que ya ningún paquete necesita."""
    return _salida(["pacman", "-Qdtq"]).split()


def tamanos(nombres: list[str] | None = None) -> dict[str, int]:
    """{paquete: bytes instalados}, leyendo `pacman -Qi` (acepta coma decimal)."""
    res: dict[str, int] = {}
    nombre = None
    for linea in _salida(["pacman", "-Qi", *(nombres or [])]).splitlines():
        if linea.startswith("Name"):
            nombre = linea.split(":", 1)[1].strip()
        elif linea.startswith("Installed Size") and nombre:
            partes = linea.split(":", 1)[1].split()
            try:
                res[nombre] = int(float(partes[0].replace(",", ".")) * 1024 ** max(0, [66, 75, 77, 71, 84].index(ord(partes[1][:1].upper()))))
            except (ValueError, IndexError):
                pass
    return res


def listar() -> list[tuple[str, int, bool, bool]]:
    """[(nombre, bytes, explícito, AUR)] de mayor a menor."""
    explicitos = set(_salida(["pacman", "-Qeq"]).split())
    foraneos = set(_salida(["pacman", "-Qmq"]).split())
    filas = [(n, b, n in explicitos, n in foraneos) for n, b in tamanos().items()]
    return sorted(filas, key=lambda f: -f[1])


def pacnew() -> list[str]:
    """Archivos .pacnew/.pacsave en /etc: configuraciones nuevas que pacman no aplicó solo."""
    return _salida(["find", "/etc", "-xdev", "(", "-name", "*.pacnew", "-o", "-name", "*.pacsave", ")"]).split()


def que_se_borraria(nombres: list[str]) -> list[str]:
    """Todo lo que `pacman -Rns` borraría (los pedidos y sus dependientes), como «nombre versión».
    Se pregunta con -Rs: pacman no acepta -n (no guardar configuraciones) junto con --print, y -n no cambia qué paquetes salen.
    No necesita root. Lanza OSError con lo que dijo pacman si no se puede (ej: lo necesita otro paquete)."""
    prog = hay("pacman")
    if not prog:
        raise OSError("pacman no está instalado")
    try:
        r = subprocess.run([prog, "-Rs", "--print", "--print-format", "%n %v", *nombres],
                           capture_output=True, text=True, timeout=120, env={**os.environ, "LC_ALL": "C"})
    except (OSError, subprocess.TimeoutExpired) as e:
        raise OSError(str(e)) from e
    if r.returncode != 0:
        raise OSError((r.stderr or "").strip() or "pacman terminó con error")
    return [l.strip() for l in r.stdout.splitlines() if l.strip()]


def desinstalar(nombres: list[str], preg: Preguntas) -> bool:
    """`sudo pacman -Rns` de esos paquetes (en la ventana, con pkexec). Pacman muestra los dependientes
    y pide su propia confirmación. True si salió bien."""
    from zipeadito import caches
    if not nombres:
        return False
    cmd = caches.comando_real(caches.Cache("paquetes", comando=["sudo", "pacman", "-Rns", *nombres], admin=True))
    if cmd is None:
        raise OSError("necesita tu contraseña: corrélo en una terminal: sudo pacman -Rns " + " ".join(nombres))
    if preg.simular:
        return False
    if cmd[0].endswith("pkexec"):
        # Sin terminal pacman no puede preguntar: Zipeadito ya confirmó, así que no se queda esperando.
        cmd.insert(cmd.index("-Rns") + 1, "--noconfirm")
    if correr_mostrando(cmd) != 0:
        raise OSError("pacman terminó con error")
    registrar("paquetes", " ".join(cmd[-len(nombres) - 1:]))
    return True
