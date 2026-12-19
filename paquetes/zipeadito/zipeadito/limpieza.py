"""Borrar dependencias regenerables y decidir qué hacer con archivos grandes."""
from __future__ import annotations

import glob
import json
import os
import re
import time

from zipeadito import borrar
from zipeadito.escaneo import Dependencia, Grande, Inventario
from zipeadito.util import Preguntas, amarillo, gris, hace, humano, negrita, rojo, verde


# Lo que permite reinstalar exactamente lo mismo después de borrar una carpeta de dependencias.
RECETAS = {
    "node_modules": ("package-lock.json", "npm-shrinkwrap.json", "pnpm-lock.yaml", "yarn.lock", "bun.lock", "bun.lockb"),
    ".venv": ("requirements*.txt", "pyproject.toml", "Pipfile", "Pipfile.lock", "poetry.lock", "uv.lock",
              "setup.py", "setup.cfg", "environment.yml"),
    "vendor": ("composer.lock",),
    "deps": ("mix.lock",),
    "Pods": ("Podfile.lock",),
}
RECETAS["venv"] = RECETAS["env"] = RECETAS[".venv"]


def falta_receta(dep: Dependencia) -> str | None:
    """Si borrar esta carpeta puede hacer perder qué versiones había instaladas, devuelve el aviso."""
    patrones = RECETAS.get(os.path.basename(dep.ruta))
    if not patrones:
        return None
    padre = os.path.dirname(dep.ruta)
    if any(glob.glob(os.path.join(glob.escape(padre), p)) for p in patrones):
        return None
    if os.path.basename(dep.ruta) == "node_modules":
        return "no hay package-lock ni otro lockfile: al reinstalar pueden venir otras versiones"
    return "no hay requirements.txt ni pyproject: no queda anotado qué paquetes tenía"


def _paquetes_python(venv: str) -> list[str]:
    out = set()
    for sp in glob.glob(os.path.join(glob.escape(venv), "lib", "python*", "site-packages")) + \
            glob.glob(os.path.join(glob.escape(venv), "Lib", "site-packages")):
        for info in glob.glob(os.path.join(glob.escape(sp), "*.dist-info")):
            m = re.fullmatch(r"(.+?)-([^-]+)\.dist-info", os.path.basename(info))
            if m and m.group(1).lower() not in ("pip", "setuptools", "wheel"):
                out.add(f"{m.group(1)}=={m.group(2)}")
    return sorted(out, key=str.lower)


def _paquetes_node(nm: str) -> list[str]:
    out = []
    try:
        nombres = sorted(os.listdir(nm))
    except OSError:
        return out
    for n in nombres:
        if n.startswith("."):
            continue
        dentro = [f"{n}/{x}" for x in sorted(os.listdir(os.path.join(nm, n)))] if n.startswith("@") and \
            os.path.isdir(os.path.join(nm, n)) else [n]
        for paquete in dentro:
            try:
                with open(os.path.join(nm, paquete, "package.json"), encoding="utf-8") as f:
                    version = json.load(f).get("version", "")
            except (OSError, ValueError, AttributeError):
                continue
            out.append(f"{paquete}@{version}" if version else paquete)
    return out


def anotar_paquetes(dep: Dependencia) -> str | None:
    """Antes de borrar dependencias sin lockfile, deja en el proyecto la lista de lo que había instalado
    (solo lee nombres y versiones; no ejecuta nada). Devuelve el archivo creado, o None."""
    nombre = os.path.basename(dep.ruta)
    if nombre == "node_modules":
        paquetes, como = _paquetes_node(dep.ruta), "npm install <cada línea>"
    elif nombre in (".venv", "venv", "env"):
        paquetes, como = _paquetes_python(dep.ruta), "pip install -r este-archivo"
    else:
        return None
    if not paquetes:
        return None
    padre = os.path.dirname(dep.ruta)
    destino = os.path.join(padre, f"zipeadito-paquetes-{nombre.lstrip('.')}.txt")
    n = 1
    while os.path.exists(destino):
        n += 1
        destino = os.path.join(padre, f"zipeadito-paquetes-{nombre.lstrip('.')}-{n}.txt")
    cabecera = (f"# Lo que había en {nombre} antes de que Zipeadito lo borrara ({time.strftime('%Y-%m-%d')}).\n"
                f"# Para reinstalar lo mismo: {como}\n")
    texto = cabecera + "\n".join(paquetes) + "\n"
    with open(destino, "x", encoding="utf-8") as f:
        f.write(texto)
    return destino


def _rel(ruta: str, raiz: str) -> str:
    r = os.path.relpath(ruta, raiz)
    return ruta if r.startswith("..") else r


def candidatas(inv: Inventario, sin_uso_seg: float, tipos: set[str] | None = None) -> list[Dependencia]:
    """Dependencias de proyectos que no se tocan hace más de `sin_uso_seg`."""
    limite = time.time() - sin_uso_seg
    uso = {p.ruta: p.ultimo_uso for p in inv.proyectos}
    out = []
    for d in inv.todas_las_dependencias():
        if tipos and d.regla.tipo not in tipos:
            continue
        ultimo = uso.get(d.proyecto, d.medida.ultima_mod)
        if ultimo <= limite:
            out.append(d)
    out.sort(key=lambda d: d.medida.bytes, reverse=True)
    return out


def mostrar_dependencias(deps: list[Dependencia], inv: Inventario) -> None:
    uso = {p.ruta: p.ultimo_uso for p in inv.proyectos}
    for i, d in enumerate(deps, 1):
        proyecto = uso.get(d.proyecto)
        acceso = hace(d.medida.ultimo_acceso) if inv.atime_confiable else "?"
        print(f"{i:>3}. {negrita(humano(d.medida.bytes)):>10}  {_rel(d.ruta, inv.raiz)}")
        print(gris(f"       {d.regla.tipo}; proyecto sin cambios {hace(proyecto)}; "
                   f"dependencias usadas por última vez {acceso}; se recrea con: {d.regla.regenerar}"))
        for aviso in avisos(d):
            print(amarillo(f"       ⚠ {aviso}"))


def avisos(d: Dependencia) -> list[str]:
    out = [d.regla.aviso] if d.regla.aviso else []
    receta = falta_receta(d)
    if receta:
        out.append(receta + " (antes de borrar te dejo la lista en el proyecto)")
    return out


def limpiar_dependencias(deps: list[Dependencia], inv: Inventario, preg: Preguntas) -> int:
    """Pregunta y borra. Devuelve bytes liberados."""
    if not deps:
        print(verde("No hay dependencias para limpiar con esos filtros."))
        return 0
    total = sum(d.medida.bytes for d in deps)
    print(negrita(f"\nDependencias y builds regenerables: {len(deps)} carpetas, {humano(total)}"))
    mostrar_dependencias(deps, inv)
    if preg.simular:
        print(amarillo(f"\n[simulación] Se liberarían {humano(total)}. No se borró nada."))
        return 0
    modo = preg.opcion("\n¿Qué hago?", {"t": "borrar todas", "u": "elegir una por una",
                                         "n": "no borrar nada"}, "n")
    if modo == "n":
        return 0
    liberado = 0
    for d in deps:
        if modo == "u" and not preg.si_no(f"¿Borrar {_rel(d.ruta, inv.raiz)} ({humano(d.medida.bytes)})?"):
            continue
        try:
            if falta_receta(d):
                lista = anotar_paquetes(d)
                if lista:
                    print(gris(f"  anoté los paquetes que tenía en {_rel(lista, inv.raiz)}"))
            borrar.borrar_definitivo(d.ruta)
            liberado += d.medida.bytes
            print(verde(f"  borrado {_rel(d.ruta, inv.raiz)}"))
        except OSError as e:
            print(rojo(f"  no pude borrar {d.ruta}: {e}"))
    print(negrita(verde(f"Liberado: {humano(liberado)}")))
    return liberado


def revisar_grandes(grandes: list[Grande], inv: Inventario, preg: Preguntas, drive=None) -> int:
    """Pregunta por cada archivo grande si se sigue necesitando."""
    if not grandes:
        print(verde("No encontré archivos grandes con ese umbral."))
        return 0
    print(negrita(f"\nArchivos grandes: {len(grandes)}, {humano(sum(g.bytes for g in grandes))}"))
    liberado = a_papelera = 0
    for i, g in enumerate(grandes, 1):
        print(f"{i:>3}. {negrita(humano(g.bytes)):>10}  {_rel(g.ruta, inv.raiz)}")
        acceso = hace(g.atime) if inv.atime_confiable else "?"
        print(gris(f"       modificado {hace(g.mtime)}, abierto por última vez {acceso}"))
        if preg.simular:
            continue
        opciones = {"m": "lo necesito, dejarlo", "b": "borrar definitivo", "p": "mandar a la papelera"}
        if drive is not None:
            opciones["d"] = "subir a Drive y borrar de acá"
        opciones["s"] = "dejar de preguntar"
        r = preg.opcion("  ¿Lo seguís necesitando?", opciones, "m")
        try:
            if r == "s":
                break
            if r in ("b", "p", "d") and not borrar.confirmar_delicada(preg, g.ruta):
                print(amarillo("  Lo dejo como está."))
                continue
            if r == "b" and preg.si_no(rojo(f"  Seguro? {os.path.basename(g.ruta)} no se puede recuperar.")):
                borrar.borrar_definitivo(g.ruta)
                liberado += g.bytes
            elif r == "p":
                borrar.a_papelera(g.ruta)
                a_papelera += g.bytes
                print(amarillo("  En la papelera. El espacio se libera cuando la vacíes."))
            elif r == "d":
                destino = drive.subir(g.ruta, relativo=_rel(os.path.dirname(g.ruta), inv.raiz))
                if destino and preg.si_no(f"  Subido y verificado en {destino}. ¿Borro la copia local?", True):
                    borrar.borrar_definitivo(g.ruta)
                    liberado += g.bytes
        except OSError as e:
            print(rojo(f"  error: {e}"))
    if preg.simular:
        print(amarillo("\n[simulación] No se tocó ningún archivo."))
    else:
        if liberado:
            print(negrita(verde(f"Liberado: {humano(liberado)}")))
        if a_papelera:
            print(amarillo(f"Movido a la papelera: {humano(a_papelera)} (sigue ocupando espacio hasta que la vacíes)"))
    return liberado
