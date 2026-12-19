"""Archivos repetidos: mismo contenido en distintos lugares."""
from __future__ import annotations

import hashlib
import os
import stat
from collections import defaultdict

from zipeadito import borrar, reglas
from zipeadito.config import registrar
from zipeadito.util import Preguntas, estado, amarillo, gris, hace, humano, negrita, punto_de_pausa, rojo, verde


def _hash(ruta: str, limite: int | None = None) -> str:
    h = hashlib.blake2b(digest_size=20)
    leido = 0
    with open(ruta, "rb") as f:
        while bloque := f.read(1024 * 1024 if limite is None else min(1024 * 1024, limite - leido)):
            punto_de_pausa()
            h.update(bloque)
            leido += len(bloque)
            if limite is not None and leido >= limite:
                break
    return h.hexdigest()


def buscar(raiz: str, minimo: int = 1024 * 1024, incluir_ocultas: bool = False) -> list[list[str]]:
    """Devuelve grupos de rutas con contenido idéntico (sin contar enlaces duros ya compartidos)."""
    raiz = os.path.realpath(os.path.expanduser(raiz))
    dev = os.stat(raiz).st_dev
    por_tam: dict[int, list[str]] = defaultdict(list)
    vistos_inodo = set()
    pila = [raiz]
    while pila:
        actual = pila.pop()
        punto_de_pausa()
        try:
            with os.scandir(actual) as it:
                entradas = list(it)
        except OSError:
            continue
        nombres = {e.name for e in entradas}
        for e in entradas:
            try:
                st = estado(e)
            except OSError:
                continue
            if stat.S_ISDIR(st.st_mode):
                if (st.st_dev == dev and not reglas.ignorar(e.name)
                        and (incluir_ocultas or not e.name.startswith("."))
                        and not reglas.no_entrar(e.name, actual, nombres)):
                    pila.append(e.path)
            elif stat.S_ISREG(st.st_mode) and st.st_size >= minimo:
                if not st.st_ino:  # Windows: os.scandir no trae el número de archivo
                    st = os.stat(e.path, follow_symlinks=False)
                clave = (st.st_dev, st.st_ino)
                if clave in vistos_inodo:
                    continue  # ya es un enlace duro de otro: no ocupa espacio extra
                vistos_inodo.add(clave)
                por_tam[st.st_size].append(e.path)
    grupos = []
    for rutas in por_tam.values():
        if len(rutas) < 2:
            continue
        por_inicio = defaultdict(list)
        for r in rutas:
            try:
                por_inicio[_hash(r, 64 * 1024)].append(r)
            except OSError:
                pass
        for candidatas in por_inicio.values():
            if len(candidatas) < 2:
                continue
            por_total = defaultdict(list)
            for r in candidatas:
                try:
                    por_total[_hash(r)].append(r)
                except OSError:
                    pass
            grupos += [sorted(g, key=lambda x: (os.path.getmtime(x), len(x))) for g in por_total.values() if len(g) > 1]
    grupos.sort(key=lambda g: os.path.getsize(g[0]) * (len(g) - 1), reverse=True)
    return grupos


def _iguales(a: str, b: str) -> bool:
    return os.path.getsize(a) == os.path.getsize(b) and _hash(a) == _hash(b)


def resolver(grupos: list[list[str]], raiz: str, preg: Preguntas) -> int:
    if not grupos:
        print(verde("No encontré archivos duplicados."))
        return 0
    total = sum(os.path.getsize(g[0]) * (len(g) - 1) for g in grupos)
    print(negrita(f"\n{len(grupos)} grupo(s) de archivos repetidos; se podrían liberar {humano(total)}"))
    print(gris("Enlace duro = cada archivo sigue en su carpeta pero comparten el mismo contenido en disco; "
               "si editás uno, cambian todos."))
    ahorro = a_papelera = 0
    for n, g in enumerate(grupos, 1):
        tam = os.path.getsize(g[0])
        print(negrita(f"\n{n}. {humano(tam)} × {len(g)} copias"))
        for i, r in enumerate(g, 1):
            print(f"   [{i}] {os.path.relpath(r, raiz)}  " + gris(f"modificado {hace(os.path.getmtime(r))}"))
        if preg.simular:
            continue
        accion = preg.opcion("  ¿Qué hago?", {"m": "dejar todo", "b": "borrar las copias",
                                             "p": "mandar las copias a la papelera",
                                             "e": "reemplazar copias por enlaces duros",
                                             "s": "dejar de preguntar"}, "m")
        if accion == "s":
            break
        if accion == "m":
            continue
        try:
            r = preg.texto(f"  ¿Cuál conservo? (1-{len(g)}, Enter = 1):", "1")
            original = g[int(r) - 1]
        except (ValueError, IndexError, EOFError):
            print(amarillo("  número no válido, no toco este grupo"))
            continue
        for copia in g:
            if copia == original:
                continue
            try:
                if not _iguales(original, copia):  # por si cambió mientras tanto
                    print(amarillo(f"  {copia} cambió, lo dejo"))
                    continue
                if accion in ("b", "p") and not borrar.confirmar_delicada(preg, copia):
                    print(amarillo(f"  {copia}: lo dejo"))
                    continue
                if accion == "b":
                    borrar.borrar_definitivo(copia)
                elif accion == "p":
                    borrar.a_papelera(copia)
                    a_papelera += tam
                    continue
                else:
                    temporal = copia + ".zipeadito-enlace"
                    os.link(original, temporal)
                    os.replace(temporal, copia)
                    registrar("enlace-duro", f"{copia} -> {original}")
                ahorro += tam
            except OSError as e:
                print(rojo(f"  error con {copia}: {e}"))
        print(verde("  listo"))
    if preg.simular:
        print(amarillo("\n[simulación] No se tocó nada."))
    else:
        if ahorro:
            print(negrita(verde(f"\nLiberado: {humano(ahorro)}")))
        if a_papelera:
            print(amarillo(f"\nMovido a la papelera: {humano(a_papelera)} (sigue ocupando espacio hasta que la vacíes)"))
    return ahorro
