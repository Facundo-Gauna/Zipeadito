"""zipeadito explorar: tabla por tamaño, navegar, borrar (papelera/definitivo) con protección y registro."""
import contextlib
import io
import os
import tempfile
import unittest
from unittest import mock

try:
    from tests import _rutas  # noqa: F401
except ImportError:
    import _rutas  # noqa: F401

from zipeadito import borrar, cli, config, explorar
from zipeadito.util import Preguntas


class ExplorarTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        t = os.path.realpath(self.tmp.name)
        self.raiz = os.path.join(t, "datos")
        os.makedirs(os.path.join(self.raiz, "sub"))
        self.grande = os.path.join(self.raiz, "grande.bin")
        self.chico = os.path.join(self.raiz, "chico.txt")
        self.dentro = os.path.join(self.raiz, "sub", "adentro.txt")
        for ruta, n in ((self.grande, 200000), (self.chico, 5000), (self.dentro, 50000)):
            with open(ruta, "wb") as f:
                f.write(b"x" * n)
        self.registro = os.path.join(t, "registro.log")
        for p in (mock.patch.object(config, "RUTA_REGISTRO", self.registro),
                  mock.patch.dict(os.environ, {"XDG_DATA_HOME": os.path.join(t, "share")})):
            p.start()
            self.addCleanup(p.stop)

    def leer_registro(self):
        with open(self.registro, encoding="utf-8") as f:
            return f.read()

    def correr(self, comandos, extra=(), ruta=None):
        out = io.StringIO()
        with mock.patch("builtins.input", side_effect=list(comandos)) as inp, contextlib.redirect_stdout(out):
            code = cli.main(["explorar", ruta or self.raiz, *extra])
        return code, out.getvalue(), inp

    def test_lista_ordenada_con_porcentaje(self):
        code, out, _ = self.correr(["q"])
        self.assertEqual(code, 0)
        self.assertRegex(out, r"%")
        self.assertLess(out.index("grande.bin"), out.index("sub/"))
        self.assertLess(out.index("sub/"), out.index("chico.txt"))
        self.assertRegex(out, r"\d+%\s+grande\.bin")

    def test_listar_devuelve_tuplas_ordenadas(self):
        filas = explorar.listar(self.raiz, 2)
        self.assertEqual(len(filas), 2)
        self.assertEqual([f[1] for f in filas], [self.grande, os.path.join(self.raiz, "sub")])
        self.assertFalse(filas[0][2])
        self.assertTrue(filas[1][2])

    def test_entrar_y_subir(self):
        code, out, _ = self.correr(["2", "..", "q"])
        self.assertEqual(code, 0)
        self.assertIn("adentro.txt", out)
        self.assertGreater(out.rindex("grande.bin"), out.index("adentro.txt"))

    def test_papelera_dice_movido_y_no_liberado(self):
        code, out, _ = self.correr(["b 1,3", "s", "q"])
        self.assertEqual(code, 0)
        self.assertIn("Movido a la papelera", out)
        self.assertNotIn("Liberado", out)
        self.assertFalse(os.path.exists(self.grande))
        self.assertFalse(os.path.exists(self.chico))
        self.assertTrue(os.path.exists(self.dentro))
        trash = os.path.join(os.environ["XDG_DATA_HOME"], "Trash", "files")
        self.assertIn("grande.bin", os.listdir(trash))
        self.assertIn("papelera", self.leer_registro())

    def test_definitivo_con_p_dice_liberado(self):
        code, out, _ = self.correr(["p", "b 1", "s", "q"])
        self.assertEqual(code, 0)
        self.assertIn("Liberado", out)
        self.assertNotIn("Movido a la papelera:", out)
        self.assertFalse(os.path.exists(self.grande))
        self.assertIn("definitivo", self.leer_registro())

    def test_opcion_definitivo(self):
        code, out, _ = self.correr(["b 1", "s", "q"], extra=["--definitivo"])
        self.assertIn("Liberado", out)
        self.assertFalse(os.path.exists(self.grande))

    def test_rechazar_confirmacion_no_toca(self):
        code, out, _ = self.correr(["b 1,2,3", "n", "q"])
        self.assertEqual(code, 0)
        self.assertTrue(all(os.path.exists(r) for r in (self.grande, self.chico, self.dentro)))
        self.assertNotIn("Liberado", out)
        self.assertNotIn("Movido a la papelera:", out)

    def test_delicada_pide_extra_y_no_la_deja(self):
        with mock.patch.object(borrar, "delicada", return_value="es de un programa"):
            code, out, inp = self.correr(["b 1", "s", "n", "q"])
        self.assertEqual(code, 0)
        self.assertTrue(os.path.exists(self.grande))
        self.assertIn("Ojo:", inp.call_args_list[2].args[0])
        self.assertEqual(inp.call_count, 4)
        self.assertNotIn("Movido a la papelera:", out)

    def test_delicada_con_si_extra_borra(self):
        with mock.patch.object(borrar, "delicada", return_value="es de un programa"):
            code, out, _ = self.correr(["b 1", "s", "s", "q"])
        self.assertFalse(os.path.exists(self.grande))
        self.assertIn("Movido a la papelera", out)

    def test_simular_no_toca_nada(self):
        code, out, _ = self.correr(["b 1", "q"], extra=["--simular"])
        self.assertEqual(code, 0)
        self.assertTrue(os.path.exists(self.grande))
        self.assertIn("simulación", out)
        self.assertFalse(os.path.exists(self.registro))
        self.assertNotIn("Liberado", out)

    def test_permiso_denegado_se_muestra_y_sigue(self):
        with mock.patch.object(borrar, "a_papelera", side_effect=PermissionError("me niego a borrar X")):
            code, out, _ = self.correr(["b 1", "s", "q"])
        self.assertEqual(code, 0)
        self.assertIn("me niego a borrar X", out)
        self.assertTrue(os.path.exists(self.grande))
        self.assertNotIn("Movido a la papelera:", out)

    def test_borrar_seleccion_devuelve_liberado_y_movido(self):
        preg = Preguntas(asumir_si=True)
        with contextlib.redirect_stdout(io.StringIO()):
            liberado, movido = explorar.borrar_seleccion([self.chico], preg, definitivo=True)
            self.assertGreater(liberado, 0)
            self.assertEqual(movido, 0)
            liberado, movido = explorar.borrar_seleccion([self.grande], preg, definitivo=False)
        self.assertEqual(liberado, 0)
        self.assertGreater(movido, 0)

    def test_ruta_inexistente_da_2(self):
        code, out, _ = self.correr([], ruta=os.path.join(self.raiz, "nada"))
        self.assertEqual(code, 2)
        self.assertIn("No existe la carpeta", out)

    def test_historial_sigue_igual(self):
        config.registrar("borrado", "/x/y", "2048", "definitivo")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(["historial"])
        self.assertEqual(code, 0)
        self.assertIn("/x/y", out.getvalue())
        self.assertIn("2.0 KB → borrado para siempre", out.getvalue())


if __name__ == "__main__":
    unittest.main()
