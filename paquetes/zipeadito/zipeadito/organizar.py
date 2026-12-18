"""Reorganizar carpetas: arma un plan de movimientos, lo muestra, pregunta y deja un registro
para poder deshacer cada movimiento con `zipeadito deshacer`."""
from __future__ import annotations

import json
import os
import re
import time
import unicodedata
from collections import defaultdict
from dataclasses import dataclass

from zipeadito.config import RUTA_REGISTRO, registrar
from zipeadito.util import Preguntas, dentro_de, amarillo, gris, negrita, rojo, verde

CARPETA_MOVIMIENTOS = os.path.join(os.path.dirname(RUTA_REGISTRO), "movimientos")

# Nombre de carpeta para agrupar por tipo de proyecto.
CARPETA_POR_TIPO = {
    "node": "web-js", "deno": "web-js", "python": "python", "notebook": "python",
    "rust": "rust", "go": "go", "java": "java", "c/c++": "c-cpp", "make": "c-cpp",
    ".net": "dotnet", "php": "php", "ruby": "ruby", "dart": "flutter", "elixir": "elixir", "r": "r",
}


@dataclass
class Movimiento:
    origen: str    # ruta absoluta de la carpeta a mover
    destino: str   # ruta absoluta final (incluye el nombre)
    motivo: str = ""


def _normalizar(nombre: str) -> str:
    s = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode().lower()
    return s


def _prefijo(nombre: str) -> str:
    """'TP1' -> 'tp', 'algebra-parcial' -> 'algebra', 'Proyecto_Final' -> 'proyecto'."""
    partes = re.findall(r"[a-z]+|\d+", _normalizar(nombre))
    return partes[0] if partes and not partes[0].isdigit() else ""


def _hijos(raiz: str) -> list[os.DirEntry]:
    with os.scandir(raiz) as it:
        return sorted((e for e in it if e.is_dir(follow_symlinks=False) and not e.name.startswith(".")),
                      key=lambda e: e.name.lower())


def plan_por_nombres(raiz: str, minimo: int = 2) -> list[Movimiento]:
    """Agrupa carpetas hermanas con nombres parecidos (TP1, TP2, tp-final → TP/)."""
    hijos = _hijos(raiz)
    existentes = {_normalizar(e.name): e.name for e in hijos}
    grupos: dict[str, list[os.DirEntry]] = defaultdict(list)
    for e in hijos:
        p = _prefijo(e.name)
        if len(p) >= 2 and _normalizar(e.name) != p:
            grupos[p].append(e)
    plan = []
    for prefijo, miembros in grupos.items():
        carpeta = existentes.get(prefijo)
        if carpeta is None and len(miembros) < minimo:
            continue
        if carpeta is None:
            # El estilo de mayúsculas que más se repite en el grupo: TP1, TP2, tp-final -> "TP".
            formas = [e.name[:len(prefijo)] for e in miembros if _normalizar(e.name[:len(prefijo)]) == prefijo]
            carpeta = max(formas, key=formas.count) if formas else prefijo
        for e in miembros:
            plan.append(Movimiento(e.path, os.path.join(raiz, carpeta, e.name), f"nombre parecido a «{carpeta}»"))
    return plan


def plan_por_tipo(raiz: str, proyectos: list, minimo: int = 2) -> list[Movimiento]:
    """Agrupa los proyectos que están sueltos en `raiz` según su lenguaje (python/, web-js/…)."""
    sueltos = [p for p in proyectos if os.path.dirname(p.ruta) == os.path.realpath(raiz)]
    grupos: dict[str, list] = defaultdict(list)
    for p in sueltos:
        tipo = next((t for t in p.tipos if t in CARPETA_POR_TIPO), None)
        if tipo:
            grupos[CARPETA_POR_TIPO[tipo]].append(p)
    existentes = {e.name for e in _hijos(raiz)}
    plan = []
    for carpeta, miembros in grupos.items():
        if len(miembros) < minimo and carpeta not in existentes:
            continue
        for p in miembros:
            if p.nombre == carpeta:
                continue
            plan.append(Movimiento(p.ruta, os.path.join(raiz, carpeta, p.nombre), f"proyecto {', '.join(p.tipos)}"))
    return plan


def plan_desde_ia(raiz: str, resultado: dict) -> list[Movimiento]:
    """Usa 'carpeta_sugerida' (carpeta donde debería quedar, relativa a raiz)."""
    plan = []
    for it in resultado.get("items", []):
        sugerida = (it.get("carpeta_sugerida") or "").strip().replace("\\", "/").strip("/")
        if not sugerida or not it.get("ruta"):
            continue
        origen = os.path.normpath(os.path.join(raiz, it["ruta"]))
        nombre = os.path.basename(origen)
        padre = os.path.dirname(sugerida) if os.path.basename(sugerida) == nombre else sugerida
        destino = os.path.normpath(os.path.join(raiz, padre, nombre))
        if destino != origen:
            plan.append(Movimiento(origen, destino, it.get("motivo", "sugerido por la IA")))
    return plan


def plan_desde_archivo(raiz: str, ruta_json: str) -> list[Movimiento]:
    """Acepta un plan exportado ({"movimientos": [...]}) o el resultado de `zipeadito ia --guardar`."""
    with open(ruta_json, encoding="utf-8") as f:
        datos = json.load(f)
    if "items" in datos:
        return plan_desde_ia(raiz, datos)
    return [Movimiento(os.path.normpath(os.path.join(raiz, m["origen"])),
                       os.path.normpath(os.path.join(raiz, m["destino"])), m.get("motivo", ""))
            for m in datos.get("movimientos", [])]


def exportar(plan: list[Movimiento], raiz: str, ruta_json: str) -> None:
    with open(ruta_json, "w", encoding="utf-8") as f:
        json.dump({"raiz": raiz, "movimientos": [
            {"origen": os.path.relpath(m.origen, raiz), "destino": os.path.relpath(m.destino, raiz),
             "motivo": m.motivo} for m in plan]}, f, ensure_ascii=False, indent=2)


def validar(plan: list[Movimiento], raiz: str) -> tuple[list[Movimiento], list[str]]:
    """Descarta movimientos peligrosos o imposibles y explica por qué."""
    raiz = os.path.realpath(raiz)
    dev = os.stat(raiz).st_dev
    ok, problemas, destinos = [], [], set()

    def dentro(r):
        return dentro_de(r, raiz)

    for m in plan:
        o, d = m.origen, m.destino
        rel = os.path.relpath(o, raiz)
        if not dentro(o) or not dentro(d) or o == raiz:
            problemas.append(f"{rel}: sale de {raiz}")
        elif os.path.islink(o) or not os.path.isdir(o):
            problemas.append(f"{rel}: no es una carpeta (o es un enlace)")
        elif d == o:
            continue
        elif dentro_de(d, o):
            problemas.append(f"{rel}: no se puede mover dentro de sí misma")
        elif os.path.lexists(d) or d in destinos:
            problemas.append(f"{rel}: ya existe {os.path.relpath(d, raiz)}, no piso nada")
        elif any(dentro_de(o, x.origen) or dentro_de(x.origen, o) for x in ok):
            problemas.append(f"{rel}: choca con otro movimiento del plan (carpeta padre/hija)")
        else:
            padre = os.path.dirname(d)
            while not os.path.exists(padre):
                padre = os.path.dirname(padre)
            if os.stat(padre).st_dev != dev:
                problemas.append(f"{rel}: el destino está en otro disco")
                continue
            ok.append(m)
            destinos.add(d)
    return ok, problemas


def avisos(m: Movimiento) -> list[str]:
    """Cosas que pueden romperse al mover un proyecto."""
    out = []
    for nombre in (".venv", "venv", "env"):
        if os.path.exists(os.path.join(m.origen, nombre, "pyvenv.cfg")):
            out.append(f"tiene {nombre}: los entornos de Python guardan la ruta; recrealo después "
                       "(o borralo antes con zipeadito limpiar)")
    if os.path.exists(os.path.join(m.origen, "CMakeCache.txt")) or os.path.exists(
            os.path.join(m.origen, "build", "CMakeCache.txt")):
        out.append("la caché de CMake guarda la ruta; borrá build/ y volvé a configurar")
    return out


def mostrar(plan: list[Movimiento], raiz: str) -> None:
    for i, m in enumerate(plan, 1):
        print(f"{i:>3}. {os.path.relpath(m.origen, raiz)}  →  {negrita(os.path.relpath(m.destino, raiz))}")
        if m.motivo:
            print(gris(f"       {m.motivo}"))
        for a in avisos(m):
            print(amarillo(f"       ojo: {a}"))


def aplicar(plan: list[Movimiento], raiz: str, preg: Preguntas) -> str | None:
    """Mueve y guarda el registro. Devuelve la ruta del registro, o None si no se movió nada."""
    modo = preg.opcion("\n¿Qué hago?", {"t": "mover todo", "u": "elegir uno por uno", "n": "nada"}, "n")
    if modo == "n":
        return None
    os.makedirs(CARPETA_MOVIMIENTOS, exist_ok=True)
    ruta_log = os.path.join(CARPETA_MOVIMIENTOS, time.strftime("%Y%m%d-%H%M%S") + ".json")
    hechos = []
    for m in plan:
        if modo == "u" and not preg.si_no(f"¿Mover {os.path.relpath(m.origen, raiz)} → "
                                          f"{os.path.relpath(m.destino, raiz)}?"):
            continue
        try:
            if os.path.lexists(m.destino):
                raise FileExistsError(f"apareció {m.destino}")
            creadas = []
            padre = os.path.dirname(m.destino)
            while not os.path.exists(padre):
                creadas.append(padre)
                padre = os.path.dirname(padre)
            os.makedirs(os.path.dirname(m.destino), exist_ok=True)
            os.rename(m.origen, m.destino)  # mismo disco: instantáneo y atómico
        except OSError as e:
            print(rojo(f"  no pude mover {m.origen}: {e}"))
            continue
        hechos.append({"origen": m.origen, "destino": m.destino, "carpetas_creadas": creadas[::-1]})
        registrar("movido", f"{m.origen} -> {m.destino}")
        with open(ruta_log, "w", encoding="utf-8") as f:  # se guarda después de cada paso
            json.dump({"raiz": raiz, "fecha": time.time(), "movimientos": hechos}, f, ensure_ascii=False, indent=2)
        print(verde(f"  movido {os.path.relpath(m.destino, raiz)}"))
    if not hechos:
        return None
    print(negrita(verde(f"\n{len(hechos)} carpetas movidas.")) + " Para volver atrás: zipeadito deshacer")
    return ruta_log


def registros() -> list[str]:
    if not os.path.isdir(CARPETA_MOVIMIENTOS):
        return []
    return sorted(os.path.join(CARPETA_MOVIMIENTOS, n) for n in os.listdir(CARPETA_MOVIMIENTOS)
                  if n.endswith(".json"))


def deshacer(ruta_log: str, preg: Preguntas) -> int:
    with open(ruta_log, encoding="utf-8") as f:
        datos = json.load(f)
    movs = datos.get("movimientos", [])
    print(negrita(f"Deshacer {len(movs)} movimientos del {time.strftime('%d/%m/%Y %H:%M', time.localtime(datos.get('fecha', 0)))}:"))
    for m in movs:
        print(f"  {m['destino']}  →  {m['origen']}")
    if preg.simular or not preg.si_no("¿Vuelvo todo a su lugar?"):
        return 0
    fallos = 0
    for m in reversed(movs):
        if not os.path.isdir(m["destino"]) or os.path.lexists(m["origen"]):
            print(rojo(f"  salteo {m['destino']}: ya no está o su lugar original está ocupado"))
            fallos += 1
            continue
        os.makedirs(os.path.dirname(m["origen"]), exist_ok=True)
        os.rename(m["destino"], m["origen"])
        registrar("deshecho", f"{m['destino']} -> {m['origen']}")
        for c in reversed(m.get("carpetas_creadas", [])):
            try:
                os.rmdir(c)  # solo si quedó vacía
            except OSError:
                pass
    if not fallos:
        os.rename(ruta_log, ruta_log + ".deshecho")
        print(verde("Todo volvió a su lugar."))
    return fallos
