"""Claves de API guardadas de forma segura: en el llavero del sistema si se puede.

- Linux: Secret Service (GNOME Keyring o KWallet), Windows: Administrador de credenciales,
  macOS: Llavero. Hace falta el paquete opcional `keyring` (pip install keyring).
- Si no hay llavero, solo con tu permiso, en un archivo que únicamente tu usuario puede leer.
- Una variable de entorno (ej. ANTHROPIC_API_KEY) siempre tiene prioridad.
Las claves nunca se escriben en el registro ni en la configuración.
"""
from __future__ import annotations

import os
import stat

from zipeadito import plataforma

SERVICIO = "zipeadito"
SERVICIOS = (SERVICIO, plataforma.NOMBRE_VIEJO)  # también se lee lo guardado cuando se llamaba «compresor»
VARIABLES = {"anthropic": "ANTHROPIC_API_KEY"}


def _keyring():
    try:
        import keyring
        from keyring.backends import fail
    except ImportError:
        return None
    try:
        if isinstance(keyring.get_keyring(), fail.Keyring):
            return None  # instalado pero sin llavero disponible
    except Exception:
        return None
    return keyring


def hay_llavero() -> bool:
    return _keyring() is not None


def _archivo(nombre: str) -> str:
    return os.path.join(plataforma.carpeta_config(), "claves", nombre)


def guardar(nombre: str, valor: str, permitir_archivo: bool = False) -> str:
    """Devuelve dónde quedó. Sin llavero y sin permiso para archivo, lanza RuntimeError."""
    valor = valor.strip()
    if not valor:
        raise ValueError("la clave está vacía")
    kr = _keyring()
    if kr is not None:
        kr.set_password(SERVICIO, nombre, valor)
        _borrar_archivo(nombre)
        return "el llavero del sistema"
    if not permitir_archivo:
        raise RuntimeError("no hay llavero del sistema disponible (instalá el paquete keyring)")
    ruta = _archivo(nombre)
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    if not plataforma.ES_WINDOWS:
        os.chmod(os.path.dirname(ruta), stat.S_IRWXU)
    fd = os.open(ruta, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(valor)
    if not plataforma.ES_WINDOWS:
        os.chmod(ruta, stat.S_IRUSR | stat.S_IWUSR)  # por si el archivo ya existía con otros permisos
    return f"un archivo que solo tu usuario puede leer ({ruta})"


def leer(nombre: str) -> str | None:
    var = VARIABLES.get(nombre)
    if var and os.environ.get(var):
        return os.environ[var]
    kr = _keyring()
    if kr is not None:
        for servicio in SERVICIOS:
            try:
                v = kr.get_password(servicio, nombre)
            except Exception:
                v = None
            if v:
                return v
    try:
        with open(_archivo(nombre), encoding="utf-8") as f:
            return f.read().strip() or None
    except OSError:
        return None


def origen(nombre: str) -> str:
    """Dónde está la clave que se va a usar, para mostrarlo (nunca muestra la clave)."""
    var = VARIABLES.get(nombre)
    if var and os.environ.get(var):
        return f"variable de entorno {var}"
    kr = _keyring()
    if kr is not None:
        for servicio in SERVICIOS:
            try:
                if kr.get_password(servicio, nombre):
                    return "llavero del sistema"
            except Exception:
                pass
    if os.path.isfile(_archivo(nombre)):
        return "archivo protegido"
    return ""


def _borrar_archivo(nombre: str) -> None:
    try:
        os.remove(_archivo(nombre))
    except OSError:
        pass


def borrar(nombre: str) -> None:
    kr = _keyring()
    if kr is not None:
        for servicio in SERVICIOS:
            try:
                kr.delete_password(servicio, nombre)
            except Exception:
                pass
    _borrar_archivo(nombre)


def enmascarar(valor: str) -> str:
    return (valor[:7] + "…" + valor[-4:]) if len(valor) > 16 else "•" * len(valor)
