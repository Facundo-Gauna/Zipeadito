"""Idioma de la interfaz. Zipeadito está escrito en español; para otros idiomas traduce lo que
muestra justo antes de mostrarlo, con un catálogo de frases (ver idiomas/en.py).

Cada frase del catálogo es el texto tal como está en el código, con {} donde va algo que cambia
(una ruta, un tamaño...). Lo que no está en el catálogo se muestra en español, así que una
traducción que falta nunca rompe nada. Para encontrar las que faltan:
    python herramientas/textos.py --faltan en
"""
from __future__ import annotations

import io
import locale
import os
import re
import sys

IDIOMAS = {"es": "Español", "en": "English"}
ACTUAL = "es"

_ANSI = re.compile(r"(\x1b\[[0-9;]*[A-Za-z])")
_LINEAS = re.compile(r"(\r\n|\n|\r)")
_HUECO = re.compile(r"\{(\d*)\}")
_cache: dict[str, tuple] = {}


def detectar(preferido: str | None = None) -> str:
    """ZIPEADITO_IDIOMA manda; después la configuración; con «auto», el idioma del sistema.
    Si el sistema no dice nada (C/POSIX) queda en español, como siempre fue."""
    elegido = (os.environ.get("ZIPEADITO_IDIOMA") or preferido or "auto").strip().lower()
    if elegido in IDIOMAS:
        return elegido
    for var in ("LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE"):
        v = os.environ.get(var, "")
        if v and v not in ("C", "POSIX") and not v.startswith("C."):
            return "es" if v.lower().startswith("es") else "en"
    nombre = ""
    try:
        nombre = locale.getlocale()[0] or ""
    except ValueError:
        pass
    if not nombre and sys.platform == "win32":
        try:
            import ctypes
            nombre = "es" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x0A else "en"
        except (AttributeError, OSError):
            nombre = ""
    if not nombre or nombre in ("C", "POSIX"):
        return "es"
    return "es" if nombre.lower().startswith(("es", "spanish")) else "en"


def activar(idioma: str) -> str:
    global ACTUAL
    ACTUAL = idioma if idioma in IDIOMAS else "es"
    return ACTUAL


def _catalogo(idioma: str):
    """(exactas, exactas sin mayúsculas, plantillas con huecos) del idioma, armadas una vez."""
    if idioma in _cache:
        return _cache[idioma]
    if idioma == "en":
        from zipeadito.idiomas.en import FRASES
    else:
        FRASES = {}
    exactas, plegadas, plantillas = {}, {}, []
    for es, otro in FRASES.items():
        if not otro:
            continue
        if "{" not in es.replace("{{", "").replace("}}", ""):
            literal = es.replace("{{", "{").replace("}}", "}")
            exactas[literal] = otro.replace("{{", "{").replace("}}", "}")
            plegadas.setdefault(literal.casefold(), exactas[literal])
            continue
        partes = re.split(r"(?<!\{)\{\}(?!\})", es)
        literales = [p.replace("{{", "{").replace("}}", "}") for p in partes]
        letras = sum(len(re.findall(r"[^\W\d_]", p)) for p in literales)
        if letras < 3:
            continue
        patron = "(.+?)".join(re.escape(p) for p in literales)
        pista = max(literales, key=len)
        # para buscarla dentro de un texto más largo: si empieza o termina con un hueco, ese hueco
        # llega hasta el borde del renglón
        suelta = None
        if literales[0].strip() or literales[-1].strip():
            suelta = re.compile(("" if literales[0] else "^") + patron + ("" if literales[-1] else "$"))
        plantillas.append((letras, pista, re.compile(f"^{patron}$", re.S), suelta, otro))
    plantillas.sort(key=lambda x: -x[0])
    _cache[idioma] = (exactas, plegadas, plantillas)
    return _cache[idioma]


def _llenar(otro: str, grupos: tuple[str, ...], idioma: str | None = None) -> str:
    idioma = idioma or ACTUAL
    grupos = tuple(_pedazos(g, idioma) if g.strip() else g for g in grupos)
    n = iter(range(len(grupos)))

    def poner(m):
        i = int(m.group(1)) if m.group(1) else next(n)
        return grupos[i] if i < len(grupos) else m.group(0)
    return _HUECO.sub(poner, otro.replace("{{", "\0").replace("}}", "\1")).replace("\0", "{").replace("\1", "}")


def _cabe(letras: int, grupos: tuple[str, ...]) -> bool:
    """Una plantilla con poco texto fijo ("{} meses") solo vale si sus huecos son cortos (un número,
    un tamaño), así no se come un renglón entero que termina igual."""
    return letras >= 6 or all(len(g.split()) <= 2 for g in grupos)


def _con_mayusculas(original: str, traducido: str) -> str:
    if original.isupper():
        return traducido.upper()
    if original[:1].isupper() and traducido[:1].islower():
        return traducido[:1].upper() + traducido[1:]
    return traducido


def _entero(texto: str, idioma: str | None = None) -> str:
    """Traduce un pedazo solo si es una frase completa del catálogo (si no, lo deja igual)."""
    idioma = idioma or ACTUAL
    if idioma == "es" or not texto.strip():
        return texto
    exactas, plegadas, plantillas = _catalogo(idioma)
    izq = texto[:len(texto) - len(texto.lstrip())]
    der = texto[len(texto.rstrip()):]
    t = texto.strip()
    if t in exactas:
        return izq + exactas[t] + der
    if t.casefold() in plegadas:
        return izq + _con_mayusculas(t, plegadas[t.casefold()]) + der
    for letras, pista, entera, _, otro in plantillas:
        if pista in t:
            m = entera.match(t)
            if m and _cabe(letras, m.groups()):
                return izq + _llenar(otro, m.groups(), idioma) + der
    return texto


def _pedazos(texto: str, idioma: str) -> str:
    entero = _entero(texto, idioma)
    if entero != texto:
        return entero
    # no es una frase entera: reemplazo las frases del catálogo que aparezcan adentro
    exactas, _, plantillas = _catalogo(idioma)
    out = texto
    for letras, pista, _, suelta, otro in plantillas:
        if suelta is not None and pista in out:
            out = suelta.sub(lambda m, otro=otro, letras=letras:
                             _llenar(otro, m.groups(), idioma) if _cabe(letras, m.groups()) else m.group(0), out)
    for es in _sueltas(idioma):
        if es in out:
            antes = r"(?<!\w)" if es[:1].isalnum() else ""
            despues = r"(?!\w)" if es[-1:].isalnum() else ""
            out = re.sub(antes + re.escape(es) + despues, exactas[es].replace("\\", "\\\\"), out)
    return out


_sueltas_cache: dict[str, list[str]] = {}


def _sueltas(idioma: str) -> list[str]:
    """Frases exactas que conviene buscar dentro de un texto más largo (dos palabras o más)."""
    if idioma not in _sueltas_cache:
        exactas = _catalogo(idioma)[0]
        _sueltas_cache[idioma] = sorted((e for e in exactas if " " in e.strip() and len(e) >= 8),
                                        key=len, reverse=True)
    return _sueltas_cache[idioma]


def traducir(texto, idioma: str | None = None, pedazos: bool = True):
    """Traduce lo que se muestra. Respeta saltos de línea, colores de terminal y espacios."""
    idioma = idioma or ACTUAL
    if idioma == "es" or not isinstance(texto, str) or not texto.strip():
        return texto
    out = []
    for linea in _LINEAS.split(texto):
        if not linea or _LINEAS.fullmatch(linea):
            out.append(linea)
            continue
        if _ANSI.search(linea):  # cada pedazo de color es una frase aparte
            partes = _ANSI.split(linea)
            out.append("".join(p if _ANSI.fullmatch(p) or not p.strip()
                               else (_pedazos(p, idioma) if pedazos else _entero(p, idioma)) for p in partes))
        else:
            out.append(_pedazos(linea, idioma) if pedazos else _entero(linea, idioma))
    return "".join(out)


class Traductor(io.TextIOBase):
    """Envuelve sys.stdout: junta cada línea y la traduce antes de escribirla."""
    _zipeadito_traduce = True

    def __init__(self, destino):
        self.destino = destino
        self.pendiente = ""

    def writable(self) -> bool:
        return True

    @property
    def encoding(self):
        return getattr(self.destino, "encoding", "utf-8")

    def isatty(self) -> bool:
        return self.destino.isatty()

    def fileno(self) -> int:
        return self.destino.fileno()

    def write(self, texto: str) -> int:
        self.pendiente += texto
        corte = max(self.pendiente.rfind("\n"), self.pendiente.rfind("\r"))
        if corte >= 0:
            listo, self.pendiente = self.pendiente[:corte + 1], self.pendiente[corte + 1:]
            self.destino.write(traducir(listo))
        return len(texto)

    def flush(self) -> None:
        if self.pendiente:
            self.destino.write(traducir(self.pendiente))
            self.pendiente = ""
        self.destino.flush()


class salida_traducida:
    """`with salida_traducida():` traduce lo que se imprime mientras dura (si el idioma no es español)."""

    def __enter__(self):
        self.antes = None
        if ACTUAL != "es" and not getattr(sys.stdout, "_zipeadito_traduce", False):
            self.antes = sys.stdout
            sys.stdout = Traductor(sys.stdout)
        return self

    def __exit__(self, *exc):
        if self.antes is not None:
            try:
                sys.stdout.flush()
            finally:
                sys.stdout = self.antes
        return False


def traducir_ayuda(parser) -> None:
    """Traduce las descripciones y ayudas de argparse (antes de que argparse las corte en renglones)."""
    import argparse
    if ACTUAL == "es":
        return
    pila = [parser]
    while pila:
        p = pila.pop()
        p.description = traducir(p.description)
        for a in p._actions:
            if a.help and a.help is not argparse.SUPPRESS:
                a.help = traducir(a.help)
            if isinstance(a, argparse._SubParsersAction):
                for c in a._choices_actions:
                    c.help = traducir(c.help)
                pila.extend(a.choices.values())
