"""Borrado seguro: definitivo o a la papelera (XDG en Linux, la del sistema en Windows y Mac)."""
from __future__ import annotations

import errno
import os
import shutil
import stat
import time
import urllib.parse

from zipeadito import plataforma
from zipeadito.config import registrar

PROTEGIDAS = plataforma.protegidas()


def _comprobar(ruta: str) -> str:
    real = os.path.realpath(ruta)
    clave = os.path.normcase(os.path.normpath(real))
    if clave in PROTEGIDAS or plataforma.mismo_camino(real, os.path.realpath(os.path.expanduser("~"))):
        raise PermissionError(f"me niego a borrar {real}")
    if os.path.islink(ruta):
        return ruta  # se borra el enlace, no lo que apunta
    return real


def _forzar_permisos(func, ruta, _exc):
    # Algunas dependencias (Go, pnpm) dejan archivos de solo lectura.
    try:
        os.chmod(os.path.dirname(ruta), stat.S_IRWXU)
        os.chmod(ruta, stat.S_IRWXU)
        func(ruta)
    except OSError:
        raise


def borrar_definitivo(ruta: str) -> None:
    ruta = _comprobar(ruta)
    if os.path.isdir(ruta) and not os.path.islink(ruta):
        shutil.rmtree(ruta, onexc=_forzar_permisos)
    else:
        os.remove(ruta)
    registrar("borrado", ruta)


def _punto_de_montaje(ruta: str) -> str:
    ruta = os.path.realpath(ruta)
    dev = os.lstat(ruta).st_dev
    while True:
        padre = os.path.dirname(ruta)
        if padre == ruta or os.lstat(padre).st_dev != dev:
            return ruta
        ruta = padre


def _existente(ruta: str) -> str:
    while not os.path.exists(ruta):
        ruta = os.path.dirname(ruta)
    return ruta


def _papelera_linux(ruta: str) -> tuple[str, str]:
    """Devuelve (carpeta Trash, base para la ruta en .trashinfo). Sigue la especificación de freedesktop:
    si el archivo está en otro disco que tu carpeta personal, usa la papelera de ese disco
    ($disco/.Trash/$uid o $disco/.Trash-$uid) para no copiar gigas de un disco al otro."""
    casa = os.path.join(os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share")), "Trash")
    if os.lstat(ruta).st_dev == os.stat(_existente(casa)).st_dev:
        return casa, ""
    top = _punto_de_montaje(ruta)
    uid = str(os.getuid())
    admin = os.path.join(top, ".Trash")
    try:
        st = os.lstat(admin)
        if stat.S_ISDIR(st.st_mode) and not stat.S_ISLNK(st.st_mode) and st.st_mode & stat.S_ISVTX:
            return os.path.join(admin, uid), top
    except OSError:
        pass
    propia = os.path.join(top, f".Trash-{uid}")
    try:
        os.makedirs(propia, mode=0o700, exist_ok=True)
        st = os.lstat(propia)
        if stat.S_ISDIR(st.st_mode) and not stat.S_ISLNK(st.st_mode) and st.st_uid == os.getuid():
            return propia, top
    except OSError:
        pass
    raise OSError(f"ese disco ({top}) no tiene papelera y no puedo crearla; usá «borrar definitivo» si estás seguro")


def a_papelera(ruta: str) -> str:
    """Linux: papelera estándar (la que ven Dolphin o Nautilus), la del mismo disco que el archivo.
    Windows/Mac: papelera del sistema. Ojo: así no se libera espacio hasta vaciar la papelera."""
    ruta = _comprobar(ruta)
    if not plataforma.ES_LINUX:
        destino = plataforma.a_papelera(ruta)
        registrar("papelera", ruta)
        return destino
    base, top = _papelera_linux(ruta)
    files, info = os.path.join(base, "files"), os.path.join(base, "info")
    os.makedirs(files, mode=0o700, exist_ok=True)
    os.makedirs(info, mode=0o700, exist_ok=True)
    nombre = os.path.basename(ruta.rstrip("/\\"))
    destino, n = nombre, 1
    while os.path.lexists(os.path.join(files, destino)) or os.path.exists(os.path.join(info, destino + ".trashinfo")):
        n += 1
        destino = f"{nombre}.{n}"
    ruta_info = os.path.relpath(ruta, top) if top else ruta
    with open(os.path.join(info, destino + ".trashinfo"), "x", encoding="utf-8") as f:
        f.write("[Trash Info]\n"
                f"Path={urllib.parse.quote(ruta_info)}\n"
                f"DeletionDate={time.strftime('%Y-%m-%dT%H:%M:%S')}\n")
    try:
        os.rename(ruta, os.path.join(files, destino))  # mismo disco: es instantáneo y no copia nada
    except OSError as e:
        if e.errno != errno.EXDEV:
            os.remove(os.path.join(info, destino + ".trashinfo"))
            raise
        shutil.move(ruta, os.path.join(files, destino))
    registrar("papelera", ruta)
    return os.path.join(files, destino)
