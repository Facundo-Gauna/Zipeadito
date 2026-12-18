"""El punto de entrada de la app sin Python: ventana, terminal y el programa de terminal de Windows."""
import contextlib
import importlib.util
import io
import os
import sys
import unittest
from unittest import mock

try:
    from tests import _rutas  # noqa: F401
except ImportError:
    import _rutas  # noqa: F401

RUTA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "empaquetar", "lanzador.py")
spec = importlib.util.spec_from_file_location("lanzador", RUTA)
lanzador = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lanzador)


class Lanzador(unittest.TestCase):
    def correr(self, argv):
        llamadas = []
        with mock.patch.object(sys, "argv", argv), \
                mock.patch("zipeadito.cli.main", side_effect=lambda a: llamadas.append(("cli", a)) or 0), \
                mock.patch("zipeadito_gui.main", side_effect=lambda: llamadas.append(("ventana",)) or 0), \
                contextlib.redirect_stdout(io.StringIO()):
            codigo = lanzador.main()
        return codigo, llamadas

    def test_la_app_sin_nada_abre_la_ventana(self):
        self.assertEqual(self.correr([r"C:\Apps\Zipeadito.exe"])[1], [("ventana",)])

    def test_la_app_con_un_comando_es_la_terminal(self):
        self.assertEqual(self.correr(["/Apps/Zipeadito", "escanear", "."])[1], [("cli", ["escanear", "."])])

    def test_mac_viejo_agrega_psn(self):
        self.assertEqual(self.correr(["/Apps/Zipeadito", "-psn_0_12345"])[1], [("ventana",)])

    def test_el_programa_de_terminal_de_windows_nunca_abre_la_ventana(self):
        _, llamadas = self.correr([r"C:\Apps\zipeadito-cli.exe"])
        self.assertEqual(llamadas, [("cli", ["--help"])])
        _, llamadas = self.correr([r"C:\Apps\ZIPEADITO-CLI.EXE", "escanear", "C:\\"])
        self.assertEqual(llamadas, [("cli", ["escanear", "C:\\"])])

    def test_con_doble_clic_espera_antes_de_cerrar(self):
        with mock.patch.object(lanzador, "abierto_con_doble_clic", return_value=True), \
                mock.patch("builtins.input", return_value="") as entrada:
            self.correr([r"C:\Apps\zipeadito-cli.exe"])
        entrada.assert_called_once()

    def test_reconoce_el_nombre(self):
        self.assertTrue(lanzador.es_terminal_de_windows(r"C:\x\zipeadito-cli.exe"))
        self.assertFalse(lanzador.es_terminal_de_windows(r"C:\x\Zipeadito.exe"))
        self.assertFalse(lanzador.abierto_con_doble_clic() if os.name != "nt" else False)


if __name__ == "__main__":
    unittest.main()
