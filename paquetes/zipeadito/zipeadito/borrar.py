"""Borrado seguro: definitivo o a la papelera (XDG en Linux, la del sistema en Windows y Mac)."""
from __future__ import annotations

import errno
import os
import shutil
import stat
import tempfile
import time
import urllib.parse

from zipeadito import idiomas, plataforma
from zipeadito.config import registrar
from zipeadito.util import dentro_de, estado, tamano_carpeta, tamano_en_disco

PROTEGIDAS = plataforma.protegidas()
INTOCABLES = [os.path.realpath(c) for c in plataforma.intocables()]


def _comprobar(ruta: str) -> str:
    """Devuelve la ruta a borrar o lanza PermissionError. Niega las carpetas protegidas exactas,
    tu carpeta personal y cualquier cosa dentro de las intocables (sistema, claves SSH/GPG)."""
    real = os.path.realpath(ruta)
    clave = os.path.normcase(os.path.normpath(real))
    if clave in PROTEGIDAS or plataforma.mismo_camino(real, os.path.realpath(os.path.expanduser("~"))):
        raise PermissionError(f"me niego a borrar {real}")
    # Un enlace se borra él, no lo que apunta: lo que importa es dónde está el enlace.
    objetivo = (os.path.join(os.path.realpath(os.path.dirname(os.path.abspath(ruta))), os.path.basename(ruta))
                if os.path.islink(ruta) else real)
    if any(dentro_de(objetivo, c) for c in INTOCABLES):
        raise PermissionError(f"me niego a borrar {objetivo}: está en una carpeta del sistema o de claves")
    if os.path.islink(ruta):
        return ruta
    return real


def delicada(ruta: str) -> str | None:
    """Por qué borrar `ruta` merece una confirmación extra, o None si es una carpeta tuya común.
    Delicadas: lo que está en carpetas ocultas de tu carpeta personal (salvo ~/.cache, que es caché),
    en carpetas de programas (~/Android, AppData, ~/Library…) y fuera de tu carpeta personal."""
    real = os.path.realpath(ruta)
    casa = os.path.realpath(plataforma.CASA)
    if any(dentro_de(real, c) for c in (os.path.realpath(p) for p in plataforma.carpetas_de_programas())):
        return "es de un programa"
    if not dentro_de(real, casa):
        if dentro_de(real, os.path.realpath(tempfile.gettempdir())):
            return None
        return "está fuera de tu carpeta personal"
    partes = os.path.relpath(real, casa).split(os.sep)
    if partes[0] == ".cache":
        return None
    if any(p.startswith(".") and p not in (".", "..") for p in partes):
        return "está en una carpeta oculta que usa un programa"
    return None


def confirmar_delicada(preg, ruta: str) -> bool:
    """True si se puede seguir: la ruta no es delicada o la persona confirmó de nuevo."""
    razon = delicada(ruta)
    if razon is None:
        return True
    return preg.si_no(f"  Ojo: {ruta} {idiomas.traducir(razon)}; borrarlo puede romper ese programa. ¿Seguro?")


def _tamano(ruta: str) -> int:
    try:
        st = os.lstat(ruta)
    except OSError:
        return 0
    if stat.S_ISDIR(st.st_mode):
        return tamano_carpeta(ruta)
    return tamano_en_disco(st)


def registrar_borrado(accion: str, ruta: str, tam: int, destino: str) -> None:
    """Anota fecha, acción, ruta, bytes y destino («definitivo» o dónde quedó en la papelera)."""
    registrar(accion, ruta, str(tam), destino)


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
    tam = _tamano(ruta)
    if os.path.isdir(ruta) and not os.path.islink(ruta):
        shutil.rmtree(ruta, onexc=_forzar_permisos)
    else:
        os.remove(ruta)
    registrar_borrado("borrado", ruta, tam, "definitivo")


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
    tam = _tamano(ruta)
    if not plataforma.ES_LINUX:
        destino = plataforma.a_papelera(ruta)
        registrar_borrado("papelera", ruta, tam, destino or "papelera")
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
    registrar_borrado("papelera", ruta, tam, os.path.join(files, destino))
    return os.path.join(files, destino)
