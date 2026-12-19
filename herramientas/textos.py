"""Lista los textos que Zipeadito muestra, para traducirlos.

    python herramientas/textos.py --faltan en     # frases que todavía no están en idiomas/en.py
    python herramientas/textos.py --generar en    # agrega las que faltan al final, vacías, para completar

En el catálogo, {} marca lo que cambia (una ruta, un tamaño). Si una frase no se muestra nunca
(un comando, un nombre interno), dejala con None y no se vuelve a pedir.
"""
from __future__ import annotations

import ast
import os
import re
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARPETAS = [os.path.join(RAIZ, "paquetes", "zipeadito", "zipeadito"),
            os.path.join(RAIZ, "paquetes", "zipeadito-ia", "zipeadito_ia"),
            os.path.join(RAIZ, "paquetes", "zipeadito-gui", "zipeadito_gui")]
# Argumentos que nunca se muestran (estilos de Tk, opciones de diseño, etc.)
CLAVES_INTERNAS = {"style", "sticky", "side", "anchor", "fill", "state", "orient", "relief", "compound", "cursor",
                   "font", "justify", "wrap", "selectmode", "show", "encoding", "errors", "mode", "newline",
                   "dest", "metavar", "choices", "action", "default", "type", "nargs", "bg", "fg", "outline",
                   "tags", "iid", "command", "sep", "end", "prog", "env", "cwd", "image", "column", "tag"}
FUNCIONES_INTERNAS = {"getattr", "hasattr", "setattr", "startswith", "endswith", "get", "pop", "setdefault",
                      "join", "split", "replace", "strip", "rstrip", "lstrip", "environ", "getenv", "compile",
                      "match", "search", "sub", "fullmatch", "findall", "finditer", "open", "add_parser",
                      "add_argument", "option_add", "configure", "map", "layout", "element_create", "theme_create",
                      "theme_use", "bind", "bind_all", "tag_configure", "event_generate", "after", "call", "eval",
                      "run", "Popen", "check_output", "which", "hay", "path", "basename", "expanduser", "loads",
                      "dumps", "encode", "decode", "strftime", "format_exc", "index", "count", "rfind", "find",
                      "isupper", "lower", "upper", "set_defaults", "add_mutually_exclusive_group", "remove",
                      "_ejecutar", "correr", "dict", "fromkeys"}


def _plantilla(nodo) -> str | None:
    if isinstance(nodo, ast.Constant) and isinstance(nodo.value, str):
        return nodo.value.replace("{", "{{").replace("}", "}}")
    if isinstance(nodo, ast.JoinedStr):
        out = []
        for v in nodo.values:
            if isinstance(v, ast.Constant):
                out.append(str(v.value).replace("{", "{{").replace("}", "}}"))
            else:
                out.append("{}")
        return "".join(out)
    return None


def _se_muestra(linea: str) -> bool:
    literal = re.sub(r"\{\}", "", linea).replace("{{", "{").replace("}}", "}")
    letras = re.findall(r"[^\W\d_]", literal)
    if len(letras) < 3:
        return False
    if re.fullmatch(r"[\w.\-/\\*~:%$<>=\[\]{}()|^+?]+", literal) and not re.search(r"[áéíóúñ¿¡]", literal, re.I):
        # una sola "palabra" técnica: la muestro solo si empieza con mayúscula y no parece código
        if not (literal[:1].isupper() and literal.rstrip(".!?:…").isalpha()):
            return False
    if re.search(r"\.(T[A-Z]\w+|py|toml|json|cfg|plist|service|timer)\b", literal) and " " not in literal.strip():
        return False
    if literal.lstrip().startswith(("-", "#!", "<?xml", "[Unit]", "import ", "from ", "def ", "%")):
        return False
    return True


def textos() -> dict[str, list[str]]:
    """{frase: [archivo:línea, ...]} de todo lo que puede llegar a la pantalla."""
    out: dict[str, list[str]] = {}
    for carpeta in CARPETAS:
        for nombre in sorted(os.listdir(carpeta)):
            if not nombre.endswith(".py"):
                continue
            ruta = os.path.join(carpeta, nombre)
            with open(ruta, encoding="utf-8") as f:
                arbol = ast.parse(f.read())
            saltar: set[int] = set()
            for nodo in ast.walk(arbol):
                if isinstance(nodo, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                    if nodo.body and isinstance(nodo.body[0], ast.Expr) and isinstance(nodo.body[0].value, ast.Constant):
                        saltar.add(id(nodo.body[0].value))
                if isinstance(nodo, ast.keyword) and nodo.arg in CLAVES_INTERNAS:
                    saltar.update(id(n) for n in ast.walk(nodo.value))
                if isinstance(nodo, ast.Call):
                    f = nodo.func
                    nombre_f = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")
                    if nombre_f in FUNCIONES_INTERNAS:
                        for a in nodo.args:
                            saltar.update(id(n) for n in ast.walk(a) if isinstance(n, ast.Constant))
                if isinstance(nodo, ast.Compare):
                    for n in [nodo.left, *nodo.comparators]:
                        saltar.update(id(x) for x in ast.walk(n) if isinstance(x, ast.Constant))
                if isinstance(nodo, ast.Subscript):
                    saltar.update(id(x) for x in ast.walk(nodo.slice) if isinstance(x, ast.Constant))
                if isinstance(nodo, ast.JoinedStr):
                    saltar.update(id(v) for v in nodo.values if isinstance(v, ast.Constant))
            rel = os.path.relpath(ruta, RAIZ)
            for nodo in ast.walk(arbol):
                if id(nodo) in saltar:
                    continue
                t = _plantilla(nodo)
                if t is None:
                    continue
                t = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", t)  # códigos de la terminal (colores, borrar renglón)
                for linea in re.split(r"\r\n|\n|\r", t):
                    linea = linea.strip()
                    if linea and _se_muestra(linea):
                        out.setdefault(linea, []).append(f"{rel}:{nodo.lineno}")
    return out


def idiomas_disponibles() -> list[str]:
    carpeta = os.path.join(CARPETAS[0], "idiomas")
    return sorted(n[:-3] for n in os.listdir(carpeta) if n.endswith(".py") and n != "__init__.py")


def _validar(idioma: str) -> str:
    """Solo acepta un idioma que ya tenga su catálogo (nada de rutas armadas con lo que se escribe)."""
    disponibles = idiomas_disponibles()
    if idioma not in disponibles:
        raise SystemExit(f"idioma desconocido: {idioma!r}; hay: {', '.join(disponibles)}")
    return disponibles[disponibles.index(idioma)]


def catalogo(idioma: str) -> dict:
    idioma = _validar(idioma)
    sys.path.insert(0, CARPETAS[0].rsplit(os.sep, 1)[0])
    import importlib
    return importlib.import_module(f"zipeadito.idiomas.{idioma}").FRASES


def faltan(idioma: str) -> dict[str, list[str]]:
    hechas = catalogo(idioma)
    return {t: d for t, d in textos().items() if t not in hechas}


def generar(idioma: str) -> int:
    idioma = _validar(idioma)
    nuevas = faltan(idioma)
    ruta = os.path.join(CARPETAS[0], "idiomas", f"{idioma}.py")
    with open(ruta, encoding="utf-8") as f:
        texto = f.read().rstrip()
    assert texto.endswith("}"), "el catálogo tiene que terminar con la llave de FRASES"
    agregado = "".join(f"    {t!r}: '',  # {d[0]}\n" for t, d in sorted(nuevas.items(), key=lambda x: x[1][0]))
    with open(ruta, "w", encoding="utf-8") as f:
        f.write(texto[:-1].rstrip() + "\n" + agregado + "}\n")
    return len(nuevas)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--faltan":
        f = faltan(sys.argv[2])
        for t, d in sorted(f.items(), key=lambda x: x[1][0]):
            print(f"{d[0]}: {t}")
        print(f"{len(f)} frases sin traducir")
        sys.exit(1 if f else 0)
    if len(sys.argv) == 3 and sys.argv[1] == "--generar":
        print(f"agregué {generar(sys.argv[2])} frases para completar")
        sys.exit(0)
    print(__doc__)
    sys.exit(2)
