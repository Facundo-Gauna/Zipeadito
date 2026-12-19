"""El escaneo cuenta una sola vez los enlaces duros (mismo st_dev, st_ino) y no entra a ~/Android."""
import os
import shutil
import tempfile
import unittest
from unittest import mock

try:
    from tests import _rutas  # noqa: F401
except ImportError:
    import _rutas  # noqa: F401

from zipeadito import plataforma
from zipeadito.escaneo import Escaner


class EnlacesDuros(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.original = os.path.join(self.tmp, "videos", "peli.mkv")
        os.makedirs(os.path.dirname(self.original))
        with open(self.original, "wb") as f:
            f.write(os.urandom(256 * 1024))
        os.makedirs(os.path.join(self.tmp, "copia"))
        self.enlace = os.path.join(self.tmp, "copia", "peli.mkv")
        os.link(self.original, self.enlace)

    def _escanear(self):
        return Escaner(umbral_grande=100 * 1024, progreso=False).escanear(self.tmp)

    def test_grande_aparece_una_sola_vez(self):
        inv = self._escanear()
        self.assertEqual(len(inv.grandes), 1)

    def test_total_no_suma_dos_veces(self):
        inv = self._escanear()
        self.assertLess(inv.total.bytes, 2 * 256 * 1024)
        self.assertGreaterEqual(inv.total.bytes, 256 * 1024)

    def test_archivos_distintos_siguen_contando(self):
        otro = os.path.join(self.tmp, "otro.bin")
        with open(otro, "wb") as f:
            f.write(os.urandom(256 * 1024))
        inv = self._escanear()
        self.assertEqual(len(inv.grandes), 2)
        self.assertGreaterEqual(inv.total.bytes, 2 * 256 * 1024)

    def test_dependencia_con_enlace_duro_se_mide_una_vez(self):
        # pnpm llena node_modules de enlaces duros a su store: medir no debe duplicarlos.
        nm = os.path.join(self.tmp, "web", "node_modules", "pkg")
        os.makedirs(nm)
        with open(os.path.join(self.tmp, "web", "package.json"), "w") as f:
            f.write("{}")
        os.link(self.original, os.path.join(nm, "a.bin"))
        os.link(self.original, os.path.join(nm, "b.bin"))
        inv = self._escanear()
        self.assertLess(inv.total.bytes, 2 * 256 * 1024)


class Android(unittest.TestCase):
    @unittest.skipUnless(plataforma.ES_LINUX, "~/Android es de Linux")
    def test_no_entra_a_android_sdk(self):
        casa = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, casa)
        sdk = os.path.join(casa, "Android", "Sdk", "system-images")
        os.makedirs(sdk)
        with open(os.path.join(sdk, "imagen.img"), "wb") as f:
            f.truncate(0)
            f.write(os.urandom(200 * 1024))
        with mock.patch.object(plataforma, "CASA", casa):
            inv = Escaner(umbral_grande=100 * 1024, progreso=False).escanear(casa)
        self.assertEqual(inv.grandes, [])


if __name__ == "__main__":
    unittest.main()
