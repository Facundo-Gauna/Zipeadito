"""La versión se escribe en VERSION y tiene que coincidir en todos lados."""
import os
import sys
import unittest

try:
    from tests import _rutas  # noqa: F401
except ImportError:
    import _rutas  # noqa: F401

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "herramientas"))
import version  # noqa: E402


class Version(unittest.TestCase):
    def test_todo_coincide_con_VERSION(self):
        self.assertEqual(version.diferencias(version.leer_version()), [])

    def test_el_paquete_informa_la_misma(self):
        import zipeadito
        self.assertEqual(zipeadito.__version__, version.leer_version())

    def test_el_changelog_tiene_la_version_actual(self):
        with open(os.path.join(RAIZ, "CHANGELOG.md"), encoding="utf-8") as f:
            self.assertIn(f"## [{version.leer_version()}]", f.read())


if __name__ == "__main__":
    unittest.main()


class PaquetesCompletos(unittest.TestCase):
    """Cada carpeta con código tiene que entrar en el paquete que se instala (si no, falla al importar)."""

    def test_pyproject_lista_todas_las_subcarpetas(self):
        import re
        raiz = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "paquetes")
        for carpeta in ("zipeadito", "zipeadito-gui", "zipeadito-ia"):
            base = os.path.join(raiz, carpeta)
            with open(os.path.join(base, "pyproject.toml"), encoding="utf-8") as f:
                listados = set(re.findall(r'"([\w.]+)"', re.search(r"^packages = \[(.*)\]$", f.read(), re.M).group(1)))
            hay = set()
            for d, subs, archivos in os.walk(base):
                subs[:] = [s for s in subs if s not in ("__pycache__", "build") and not s.endswith(".egg-info")]
                if "__init__.py" in archivos:
                    hay.add(os.path.relpath(d, base).replace(os.sep, "."))
            self.assertEqual(listados, hay, carpeta)
