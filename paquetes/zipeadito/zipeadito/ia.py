"""Puente con los conectores de IA (paquete opcional zipeadito-ia).

Zipeadito funciona completo sin IA. Con el paquete zipeadito-ia instalado se puede pedir
a un modelo que clasifique proyectos y proponga cómo reorganizarlos (por tema o contenido,
no solo por nombre). Acá queda lo que no depende de ningún proveedor: armar el resumen
que se manda (solo metadatos, salvo que pidas el comienzo del README).
"""
from __future__ import annotations

import os
from collections import Counter

from zipeadito.escaneo import Inventario
from zipeadito.util import hace, humano

FALTA = ("Los conectores de IA no están instalados. Se agregan con el paquete zipeadito-ia: "
         "pestaña Dependencias de la interfaz, `zipeadito dependencias --instalar` o el instalador.")
MODELOS_DEFECTO = {"anthropic": "claude-opus-5-5", "ollama": "llama3.2"}


def conectores():
    """El módulo zipeadito_ia si está instalado, si no None."""
    try:
        import zipeadito_ia
    except ImportError:
        return None
    return zipeadito_ia


def disponible() -> bool:
    return conectores() is not None


def _necesito():
    m = conectores()
    if m is None:
        raise RuntimeError(FALTA)
    return m


def resumen(inv: Inventario, enviar_contenido: bool, maximo: int = 300) -> list[dict]:
    items = []
    for p in inv.proyectos[:maximo]:
        exts = Counter()
        for _raiz, dirs, archivos in os.walk(p.ruta):
            dirs[:] = [d for d in dirs if not d.startswith(".") and d != "node_modules"]
            for a in archivos:
                exts[os.path.splitext(a)[1].lower() or "(sin ext)"] += 1
            if sum(exts.values()) > 2000:
                break
        item = {
            "ruta": os.path.relpath(p.ruta, inv.raiz),
            "tipos": p.tipos,
            "tamano": humano(p.total.bytes),
            "dependencias": humano(p.bytes_dependencias),
            "sin_cambios": hace(p.ultimo_uso),
            "extensiones": dict(exts.most_common(8)),
        }
        if enviar_contenido:
            for nombre in ("README.md", "README", "readme.md", "README.txt"):
                ruta = os.path.join(p.ruta, nombre)
                if os.path.isfile(ruta):
                    with open(ruta, encoding="utf-8", errors="replace") as f:
                        item["readme"] = f.read(600)
                    break
        items.append(item)
    return items



def clasificar(datos: list[dict], cfg: dict) -> dict:
    return _necesito().clasificar(datos, cfg)


def probar(cfg: dict) -> tuple[bool, str]:
    m = conectores()
    if m is None:
        return False, FALTA
    return m.probar(cfg)


def claves():
    """El módulo de claves (llavero del sistema), que vive en zipeadito-ia."""
    return _necesito().claves
