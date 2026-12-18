"""Lista de lo que comprimiste: de qué carpeta salió, dónde quedó el comprimido y si está en Drive.
Sirve para restaurar después con un solo comando."""
from __future__ import annotations

import json
import os
import time

from zipeadito.config import RUTA_REGISTRO

RUTA = os.path.join(os.path.dirname(RUTA_REGISTRO), "archivados.json")


def cargar() -> list[dict]:
    try:
        with open(RUTA, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def _guardar(items: list[dict]) -> None:
    os.makedirs(os.path.dirname(RUTA), exist_ok=True)
    tmp = RUTA + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=2)
    os.replace(tmp, RUTA)


def anotar(origen: str, archivo_local: str, formato: str, bytes_original: int, bytes_comprimido: int) -> dict:
    items = cargar()
    nombre = os.path.basename(archivo_local)
    item = {"nombre": nombre, "origen": origen, "local": archivo_local, "remoto": "",
            "formato": formato, "bytes_original": bytes_original, "bytes": bytes_comprimido,
            "fecha": time.time(), "original_borrado": False}
    # misma carpeta comprimida de nuevo: reemplaza la entrada vieja
    items = [i for i in items if not (i["origen"] == origen and i["nombre"] == nombre)]
    items.append(item)
    _guardar(items)
    return item


def actualizar(item: dict, **cambios) -> None:
    items = cargar()
    for i in items:
        if i["origen"] == item["origen"] and i["nombre"] == item["nombre"]:
            i.update(cambios)
    item.update(cambios)
    _guardar(items)


def buscar(texto: str) -> list[dict]:
    """Coincidencia por nombre del comprimido, nombre de la carpeta o ruta original."""
    t = texto.rstrip("/")
    exactos = [i for i in cargar() if t in (i["nombre"], i["origen"], os.path.basename(i["origen"]),
                                           os.path.realpath(os.path.expanduser(t)))]
    if exactos:
        return exactos
    t = t.lower()
    return [i for i in cargar() if t in i["nombre"].lower() or t in i["origen"].lower()]
