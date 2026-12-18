"""Restaurar desde la línea de comandos, de punta a punta, y lo que queda anotado después."""
import contextlib
import io
import os
import shutil
import tempfile
import unittest
from unittest import mock

try:
    from tests import _rutas  # noqa: F401
except ImportError:
    import _rutas  # noqa: F401

from zipeadito import archivado, archivados, cli


class RestaurarDesdeLaLista(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        p = mock.patch.object(archivados, "RUTA", os.path.join(self.tmp, "archivados.json"))
        p.start()
        self.addCleanup(p.stop)
        self.carpeta = os.path.join(self.tmp, "facultad", "TP1")
        os.makedirs(os.path.join(self.carpeta, "src"))
        with open(os.path.join(self.carpeta, "src", "main.py"), "w") as f:
            f.write("print('hola')\n")
        destino = os.path.join(self.tmp, "comprimidos")
        self.archivo = archivado.comprimir(self.carpeta, destino, archivado.Plan("zip", "rapido", ""), set())
        item = archivados.anotar(self.carpeta, self.archivo, "zip", 100, os.path.getsize(self.archivo))
        archivados.actualizar(item, original_borrado=True)
        shutil.rmtree(self.carpeta)

    def _restaurar(self, *respuestas):
        with mock.patch("builtins.input", side_effect=list(respuestas)), \
                contextlib.redirect_stdout(io.StringIO()) as salida:
            codigo = cli.main(["restaurar", "TP1"])
        return codigo, salida.getvalue()

    def test_vuelve_a_su_lugar_y_ya_no_figura_como_borrada(self):
        codigo, _ = self._restaurar("s", "n")   # ¿Sigo? sí, ¿borro el comprimido? no
        self.assertEqual(codigo, 0)
        with open(os.path.join(self.carpeta, "src", "main.py")) as f:
            self.assertEqual(f.read(), "print('hola')\n")
        (item,) = archivados.cargar()
        self.assertFalse(item["original_borrado"])
        self.assertEqual(item["local"], self.archivo)
        self.assertTrue(os.path.isfile(self.archivo))

    def test_si_borra_el_comprimido_lo_anota(self):
        codigo, _ = self._restaurar("s", "s")
        self.assertEqual(codigo, 0)
        self.assertFalse(os.path.exists(self.archivo))
        (item,) = archivados.cargar()
        self.assertEqual(item["local"], "")
        self.assertFalse(item["original_borrado"])

    def test_no_pisa_una_carpeta_que_ya_existe(self):
        os.makedirs(self.carpeta)
        codigo, salida = self._restaurar()
        self.assertEqual(codigo, 1)
        self.assertIn("No piso nada", salida)


if __name__ == "__main__":
    unittest.main()
