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
