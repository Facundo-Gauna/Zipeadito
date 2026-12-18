"""Un comprimido preparado a propósito no puede escribir fuera de la carpeta al restaurarlo."""
import io
import os
import shutil
import subprocess
import tarfile
import tempfile
import unittest
import zipfile

try:
    from tests import _rutas  # noqa: F401
except ImportError:
    import _rutas  # noqa: F401

from zipeadito import archivado, util

MALOS = ["../afuera.txt", "sub/../../afuera2.txt"]


class ComprimidosMalintencionados(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.en = os.path.join(self.tmp, "a", "b", "destino")

    def _nada_afuera(self):
        for raiz, _, archivos in os.walk(self.tmp):
            for a in archivos:
                ruta = os.path.join(raiz, a)
                if a.startswith("afuera"):
                    self.assertTrue(ruta.startswith(self.en + os.sep), f"escribió afuera: {ruta}")

    def _tar(self, ruta, modo):
        with tarfile.open(ruta, modo) as t:
            for nombre in MALOS + ["bien/ok.txt"]:
                info = tarfile.TarInfo(nombre)
                info.size = 3
                t.addfile(info, io.BytesIO(b"mal"))

    def test_zip(self):
        ruta = os.path.join(self.tmp, "malo.zip")
        with zipfile.ZipFile(ruta, "w") as z:
            for nombre in MALOS + ["bien/ok.txt"]:
                z.writestr(nombre, "mal")
        try:
            archivado.extraer(ruta, self.en)
        except Exception:
            pass
        self._nada_afuera()

    def test_tar_xz(self):
        ruta = os.path.join(self.tmp, "malo.tar.xz")
        self._tar(ruta, "w:xz")
        with self.assertRaises((tarfile.TarError, OSError, RuntimeError)):
            archivado.extraer(ruta, self.en)
        self._nada_afuera()

    @unittest.skipUnless(util.hay("zstd") or archivado._zstd_py, "hace falta zstd")
    def test_tar_zst(self):
        tar = os.path.join(self.tmp, "malo.tar")
        self._tar(tar, "w")
        ruta = tar + ".zst"
        if archivado._zstd_py:
            with open(tar, "rb") as f, archivado._zstd_py.open(ruta, "wb") as z:
                z.write(f.read())
        else:
            subprocess.run(["zstd", "-q", tar, "-o", ruta], check=True)
        try:
            archivado.extraer(ruta, self.en)
        except Exception:
            pass
        self._nada_afuera()


if __name__ == "__main__":
    unittest.main()
