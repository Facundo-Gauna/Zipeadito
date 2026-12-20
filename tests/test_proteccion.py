"""Protección de borrado por carpetas padre, zona delicada y registro de lo borrado (historial)."""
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

from zipeadito import borrar, cli, config, duplicados, limpieza, plataforma
from zipeadito.escaneo import Grande, Inventario
from zipeadito.util import Preguntas


class Proteccion(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)

    @unittest.skipUnless(plataforma.ES_LINUX, "rutas de Linux")
    def test_niega_lo_que_esta_adentro_de_carpetas_del_sistema(self):
        for ruta in ("/usr/lib/libc.so.6", "/etc/fstab", "/boot/vmlinuz-linux", "/var/lib/pacman"):
            with self.assertRaises(PermissionError, msg=ruta):
                borrar._comprobar(ruta)

    def test_niega_claves_ssh_y_gpg(self):
        for ruta in ("~/.ssh/id_ed25519", "~/.gnupg/pubring.kbx", "~/.ssh"):
            with self.assertRaises(PermissionError, msg=ruta):
                borrar._comprobar(os.path.expanduser(ruta))

    def test_sigue_negando_las_exactas_de_antes(self):
        for ruta in ("/", os.path.expanduser("~"), "/usr"):
            with self.assertRaises(PermissionError):
                borrar._comprobar(ruta)

    def test_permite_carpetas_normales(self):
        archivo = os.path.join(self.tmp, "a.txt")
        open(archivo, "w").close()
        self.assertEqual(borrar._comprobar(archivo), os.path.realpath(archivo))

    def test_enlace_a_carpeta_del_sistema_se_puede_borrar(self):
        # Se borra el enlace, no /usr/lib: no hay motivo para negarse.
        enlace = os.path.join(self.tmp, "lib")
        os.symlink("/usr/lib", enlace)
        self.assertEqual(borrar._comprobar(enlace), enlace)

    def test_carpeta_padre_que_es_enlace_al_sistema_o_a_ssh(self):
        os.symlink("/usr", os.path.join(self.tmp, "lnk"))
        with self.assertRaises(PermissionError):
            borrar._comprobar(os.path.join(self.tmp, "lnk", "bin", "env"))
        ssh = os.path.expanduser("~/.ssh")
        if os.path.isdir(ssh):
            os.symlink(ssh, os.path.join(self.tmp, "lnk2"))
            with self.assertRaises(PermissionError):
                borrar._comprobar(os.path.join(self.tmp, "lnk2", "k"))

    def test_zona_delicada(self):
        casa = plataforma.CASA
        for rel in (".local/share/Steam", ".config/kitty", ".mozilla/firefox", "Android/Sdk/platforms"):
            self.assertIsNotNone(borrar.delicada(os.path.join(casa, rel)), rel)
        for rel in (".cache/yay", ".cache", "Documentos/tp1", "Descargas/peli.mkv"):
            self.assertIsNone(borrar.delicada(os.path.join(casa, rel)), rel)

    def test_confirmar_delicada_pide_un_si_extra(self):
        ruta = os.path.join(plataforma.CASA, ".local", "share", "algo")
        preg = mock.Mock()
        preg.si_no.return_value = False
        self.assertFalse(borrar.confirmar_delicada(preg, ruta))
        preg.si_no.assert_called_once()
        preg.si_no.reset_mock()
        self.assertTrue(borrar.confirmar_delicada(preg, os.path.join(self.tmp, "x")))
        preg.si_no.assert_not_called()


class Registro(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.log = os.path.join(self.tmp, "estado", "registro.log")
        p = mock.patch.object(config, "RUTA_REGISTRO", self.log)
        p.start()
        self.addCleanup(p.stop)
        self.carpeta = os.path.join(self.tmp, "datos", "viejo")
        os.makedirs(self.carpeta)
        with open(os.path.join(self.carpeta, "a.bin"), "wb") as f:
            f.write(b"x" * 50_000)

    def _lineas(self):
        with open(self.log, encoding="utf-8") as f:
            return [line.rstrip("\n").split("\t") for line in f]

    def test_borrado_definitivo_anota_ruta_tamano_y_destino(self):
        borrar.borrar_definitivo(self.carpeta)
        fecha, accion, ruta, tam, destino = self._lineas()[-1]
        self.assertEqual((accion, ruta, destino), ("borrado", os.path.realpath(self.carpeta), "definitivo"))
        self.assertGreaterEqual(int(tam), 50_000)
        self.assertRegex(fecha, r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d$")

    def test_papelera_anota_a_donde_fue(self):
        with mock.patch.dict(os.environ, {"XDG_DATA_HOME": os.path.join(self.tmp, "share")}):
            final = borrar.a_papelera(self.carpeta)
        _, accion, ruta, tam, destino = self._lineas()[-1]
        self.assertEqual((accion, ruta, destino), ("papelera", os.path.realpath(self.carpeta), final))
        self.assertGreaterEqual(int(tam), 50_000)

    def test_tabuladores_y_saltos_no_rompen_las_columnas(self):
        raro = os.path.join(self.tmp, "datos", "a\tb\nc")
        with open(raro, "w") as f:
            f.write("x")
        borrar.borrar_definitivo(raro)
        self.assertEqual(len(self._lineas()[-1]), 5)

    def _cli(self, *args):
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            codigo = cli.main(list(args))
        return codigo, salida.getvalue()

    def test_historial_muestra_lo_borrado(self):
        borrar.borrar_definitivo(self.carpeta)
        codigo, texto = self._cli("historial")
        self.assertEqual(codigo, 0)
        self.assertIn(os.path.realpath(self.carpeta), texto)
        self.assertIn("borrado para siempre", texto)
        self.assertIn("KB", texto)

    def test_historial_filtra(self):
        borrar.borrar_definitivo(self.carpeta)
        codigo, texto = self._cli("historial", "--buscar", "no-existe-esto")
        self.assertEqual(codigo, 0)
        self.assertNotIn(os.path.realpath(self.carpeta), texto)

    def test_historial_vacio(self):
        codigo, texto = self._cli("historial")
        self.assertEqual(codigo, 0)
        self.assertIn("Todavía no hay nada anotado", texto)

    def test_lineas_viejas_de_tres_columnas_se_siguen_leyendo(self):
        os.makedirs(os.path.dirname(self.log))
        with open(self.log, "w", encoding="utf-8") as f:
            f.write("2025-12-18 10:00:00\tborrado\t/home/x/viejo\n")
        codigo, texto = self._cli("historial")
        self.assertEqual(codigo, 0)
        self.assertIn("/home/x/viejo", texto)


class ConfirmacionExtraEnFlujos(unittest.TestCase):
    """Si la ruta es delicada, «borrar» o «papelera» piden un segundo sí; con «no» no se toca nada."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        for p in (mock.patch.object(config, "RUTA_REGISTRO", os.path.join(self.tmp, "r.log")),
                  mock.patch.object(borrar, "delicada", return_value="es de un programa")):
            p.start()
            self.addCleanup(p.stop)

    def _archivo(self, nombre, contenido=b"z" * 4096):
        ruta = os.path.join(self.tmp, nombre)
        with open(ruta, "wb") as f:
            f.write(contenido)
        return ruta

    def test_grandes_no_borra_sin_el_segundo_si(self):
        ruta = self._archivo("grande.bin")
        inv = Inventario(raiz=self.tmp, atime_confiable=True)
        respuestas = iter(["b", "s", "n"])  # borrar, «Seguro?» sí, «Ojo… ¿Seguro?» no
        with mock.patch("builtins.input", lambda *_: next(respuestas)), \
                contextlib.redirect_stdout(io.StringIO()):
            liberado = limpieza.revisar_grandes([Grande(ruta, 4096, 0, 0, None)], inv, Preguntas())
        self.assertTrue(os.path.exists(ruta))
        self.assertEqual(liberado, 0)

    def test_duplicados_no_borra_sin_el_segundo_si(self):
        a, b = self._archivo("a.bin"), self._archivo("b.bin")
        respuestas = iter(["b", "1", "n"])
        with mock.patch("builtins.input", lambda *_: next(respuestas)), \
                contextlib.redirect_stdout(io.StringIO()):
            ahorro = duplicados.resolver([[a, b]], self.tmp, Preguntas())
        self.assertTrue(os.path.exists(a) and os.path.exists(b))
        self.assertEqual(ahorro, 0)

    def test_duplicados_a_la_papelera_no_cuenta_como_liberado(self):
        a, b = self._archivo("a.bin"), self._archivo("b.bin")
        respuestas = iter(["p", "1", "s"])
        salida = io.StringIO()
        with mock.patch.dict(os.environ, {"XDG_DATA_HOME": os.path.join(self.tmp, "share")}), \
                mock.patch("builtins.input", lambda *_: next(respuestas)), contextlib.redirect_stdout(salida):
            ahorro = duplicados.resolver([[a, b]], self.tmp, Preguntas())
        self.assertTrue(os.path.exists(a))
        self.assertFalse(os.path.exists(b))
        self.assertEqual(ahorro, 0)
        self.assertIn("Movido a la papelera", salida.getvalue())
        self.assertNotIn("Liberado", salida.getvalue())


if __name__ == "__main__":
    unittest.main()
