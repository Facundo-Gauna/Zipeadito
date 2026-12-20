"""La versión de Zipeadito vive en el archivo VERSION de la raíz. Este programa la copia a todos los
lugares que la necesitan (los tres paquetes, las dependencias entre ellos y los README).

    python herramientas/version.py           # vuelve a copiar la de VERSION
    python herramientas/version.py 0.7.0     # cambia a 0.7.0 en todos lados
    python herramientas/version.py --revisar # solo avisa si algo no coincide (lo usan las pruebas)
"""
from __future__ import annotations

import os
import re
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
V = r"\d+\.\d+\.\d+(?:[a-z]+\d*)?"

# (archivo, patrón con un grupo antes y otro después de la versión)
LUGARES = [
    ("paquetes/zipeadito/zipeadito/__init__.py", rf'(__version__ = "){V}(")'),
    ("paquetes/zipeadito-gui/zipeadito_gui/__init__.py", rf'(__version__ = "){V}(")'),
    ("paquetes/zipeadito-ia/zipeadito_ia/__init__.py", rf'(__version__ = "){V}(")'),
    ("paquetes/zipeadito-gui/pyproject.toml", rf'("zipeadito>=){V}(")'),
    ("paquetes/zipeadito-ia/pyproject.toml", rf'("zipeadito>=){V}(")'),
    ("README.md", rf"(badge/version-){V}(-)"),
    ("README.md", rf"(^Version ){V}(\.)"),
    ("README.es.md", rf"(badge/versi%C3%B3n-){V}(-)"),
    ("README.es.md", rf"(^Versión ){V}(\.)"),
]


def leer_version() -> str:
    with open(os.path.join(RAIZ, "VERSION"), encoding="utf-8") as f:
        return f.read().strip()


def diferencias(version: str) -> list[str]:
    malas = []
    for archivo, patron in LUGARES:
        with open(os.path.join(RAIZ, archivo), encoding="utf-8") as f:
            texto = f.read()
        m = re.search(patron.replace(V, f"(?P<v>{V})"), texto, re.M)
        if not m:
            malas.append(f"{archivo}: no encontré dónde va la versión")
        elif m.group("v") != version:
            malas.append(f"{archivo}: dice {m.group('v')}")
    return malas


def aplicar(version: str) -> None:
    if not re.fullmatch(V, version):
        sys.exit(f"«{version}» no parece una versión (ejemplo: 0.7.0)")
    with open(os.path.join(RAIZ, "VERSION"), "w", encoding="utf-8") as f:
        f.write(version + "\n")
    for archivo, patron in LUGARES:
        ruta = os.path.join(RAIZ, archivo)
        with open(ruta, encoding="utf-8") as f:
            texto = f.read()
        nuevo, n = re.subn(patron, lambda m: m.group(1) + version + m.group(2), texto, flags=re.M)
        if n == 0:
            sys.exit(f"{archivo}: no encontré dónde va la versión")
        with open(ruta, "w", encoding="utf-8", newline="") as f:
            f.write(nuevo)
    print(f"Versión {version} en todos lados. Acordate de anotar los cambios en CHANGELOG.md.")


if __name__ == "__main__":
    if sys.argv[1:] == ["--revisar"]:
        malas = diferencias(leer_version())
        print("\n".join(malas) or "Todo coincide con VERSION.")
        sys.exit(1 if malas else 0)
    aplicar(sys.argv[1] if len(sys.argv) > 1 else leer_version())
