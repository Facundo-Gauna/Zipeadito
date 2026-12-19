"""Explorador interactivo de disco: muestra qué ocupa más y deja borrar (papelera o definitivo)."""
from __future__ import annotations

import os
import stat

from zipeadito import borrar, idiomas
from zipeadito.util import amarillo, gris, humano, negrita, parse_seleccion, rojo, tamano_carpeta, tamano_en_disco, verde


def _tamano(ruta: str) -> tuple[int, bool]:
    try:
        st = os.lstat(ruta)
    except OSError:
        return 0, False
    if stat.S_ISDIR(st.st_mode):
        return tamano_carpeta(ruta), True
    return tamano_en_disco(st), False


def listar(carpeta: str, n: int | None = 30) -> list[tuple[int, str, bool]]:
    """[(bytes en disco, ruta, es_carpeta)] de lo que hay en `carpeta`, de mayor a menor (sin seguir enlaces)."""
    filas = []
    try:
        nombres = os.listdir(carpeta)
    except OSError:
        return []
    for nombre in nombres:
        ruta = os.path.join(carpeta, nombre)
        tam, es_dir = _tamano(ruta)
        filas.append((tam, ruta, es_dir))
    filas.sort(key=lambda f: (-f[0], f[1]))
    return filas if n is None else filas[:n]


def borrar_seleccion(rutas: list[str], preg, definitivo: bool = False) -> tuple[int, int]:
    """Borra lo elegido tras confirmar. Devuelve (liberado, movido a la papelera) en bytes.
    Pregunta una vez en general y de nuevo por cada ruta delicada. Muestra los errores y sigue."""
    if not rutas:
        return 0, 0
    tamanos = {r: _tamano(r)[0] for r in rutas}
    print(negrita("Voy a borrar definitivamente:" if definitivo else "Voy a mandar a la papelera:"))
    for r in rutas:
        print(f"  {humano(tamanos[r]):>9}  {r}")
    if preg.simular:
        print(gris("(simulación: no se borró nada)"))
        return 0, 0
    if not preg.si_no(f"¿Borro estos {len(rutas)} elementos ({humano(sum(tamanos.values()))})?"):
        return 0, 0
    liberado = movido = 0
    for r in rutas:
        if not borrar.confirmar_delicada(preg, r):
            print(gris(f"  me quedo con {r}"))
            continue
        try:
            if definitivo:
                borrar.borrar_definitivo(r)
                liberado += tamanos[r]
            else:
                borrar.a_papelera(r)
                movido += tamanos[r]
        except (PermissionError, OSError) as e:
            print(rojo(f"  {e}"))
    return liberado, movido


def _mostrar(carpeta: str, n: int, filas_todas: list) -> list:
    total = sum(f[0] for f in filas_todas) or 1
    filas = filas_todas[:n]
    print(negrita(f"\n{carpeta}  ({humano(sum(f[0] for f in filas_todas))})"))
    for i, (tam, ruta, es_dir) in enumerate(filas, 1):
        nombre = os.path.basename(ruta) + ("/" if es_dir else "")
        print(f"{i:>4}  {humano(tam):>9}  {tam * 100 / total:>3.0f}%  {nombre}")
    if not filas:
        print(gris("  (vacía)"))
    return filas


def explorar(carpeta: str, preg, n: int = 30, definitivo: bool = False) -> int:
    carpeta = os.path.abspath(os.path.expanduser(carpeta))
    while True:
        filas = _mostrar(carpeta, n, listar(carpeta, None))
        modo = idiomas.traducir("borrado definitivo" if definitivo else "papelera")
        orden = preg.texto(f"[{modo}] N = entrar · .. = subir · b 1,3-5 = borrar · p = papelera/definitivo · q = salir:",
                           "q").strip()
        low = orden.lower()
        if low in ("q", "salir"):
            return 0
        if orden == "..":
            carpeta = os.path.dirname(carpeta)
        elif low == "p":
            definitivo = not definitivo
            print(amarillo("Ahora borro definitivamente (no se puede deshacer)." if definitivo
                           else "Ahora mando a la papelera."))
        elif low.startswith("b"):
            elegidos = parse_seleccion(orden[1:], len(filas))
            if not elegidos:
                print(gris("No elegiste ninguno. Ejemplo: b 1,3-5"))
                continue
            liberado, movido = borrar_seleccion([filas[i - 1][1] for i in elegidos], preg, definitivo)
            if definitivo and liberado:
                print(verde(f"Liberado: {humano(liberado)}"))
            elif movido:
                print(verde(f"Movido a la papelera: {humano(movido)} (sigue ocupando espacio hasta que la vacíes)"))
        elif orden.isdigit() and 1 <= int(orden) <= len(filas):
            _, ruta, es_dir = filas[int(orden) - 1]
            if es_dir and not os.path.islink(ruta):
                carpeta = ruta
            else:
                print(gris("Eso no es una carpeta."))
        else:
            print(gris("No entendí ese comando."))
