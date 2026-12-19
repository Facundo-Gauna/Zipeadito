"""Un comprimido preparado a propósito no puede escribir fuera de la carpeta al restaurarlo."""
import io
import os
import shutil
import subprocess
import tarfile
import tempfile
import unittest
from unittest import mock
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


class ZipSlipAlVerificar(unittest.TestCase):
    """Verificar un .tar nunca abre un archivo fuera de la carpeta, diga lo que diga el comprimido."""

    def setUp(self):
        self.base = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.base, True)
        self.proyecto = os.path.join(self.base, "dentro", "TP1")
        os.makedirs(self.proyecto)
        with open(os.path.join(self.proyecto, "a.txt"), "w") as f:
            f.write("hola")
        with open(os.path.join(self.base, "secreto.txt"), "w") as f:
            f.write("no tocar")
        self.padre = os.path.dirname(self.proyecto)
        self.entradas = archivado.listar(self.proyecto)

    def _tar_con(self, nombres):
        ruta = os.path.join(self.base, "malo.tar")
        with tarfile.open(ruta, "w") as t:
            for nombre, datos in nombres:
                info = tarfile.TarInfo(nombre)
                info.size = len(datos)
                t.addfile(info, io.BytesIO(datos))
        return ruta

    def test_un_nombre_con_puntos_no_hace_leer_afuera(self):
        leidos = []
        original = archivado._sha256
        tar = self._tar_con([("TP1/a.txt", b"hola"), ("../secreto.txt", b"otra cosa"),
                             (os.path.join(self.base, "secreto.txt"), b"otra cosa")])
        with mock.patch.object(archivado, "_sha256", side_effect=lambda r: (leidos.append(r), original(r))[1]):
            archivado.verificar(tar, self.padre, self.entradas, "tar")
        self.assertEqual([os.path.realpath(r) for r in leidos],
                         [os.path.realpath(os.path.join(self.proyecto, "a.txt"))])

    def test_una_entrada_que_apunta_afuera_se_rechaza(self):
        mala = archivado.Entrada("../secreto.txt", "f", 4)
        with self.assertRaises(RuntimeError):
            archivado._ruta_original(self.padre, mala)
        with self.assertRaises(RuntimeError):
            archivado._ruta_original(self.padre, archivado.Entrada(os.path.join(self.base, "secreto.txt"), "f", 4))
        self.assertEqual(archivado._ruta_original(self.padre, self.entradas[-1]),
                         os.path.realpath(os.path.join(self.padre, self.entradas[-1].rel)))


class HerramientaDeTextos(unittest.TestCase):
    """herramientas/textos.py solo acepta idiomas que tienen catálogo: nada de rutas armadas a mano."""

    def setUp(self):
        import importlib.util
        raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        spec = importlib.util.spec_from_file_location("textos", os.path.join(raiz, "herramientas", "textos.py"))
        self.textos = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.textos)

    def test_rechaza_rutas(self):
        for malo in ("../../../etc/passwd", "/tmp/x", "en/../../x", "en.py", "", "__init__"):
            with self.assertRaises(SystemExit):
                self.textos.generar(malo)
            with self.assertRaises(SystemExit):
                self.textos.catalogo(malo)

    def test_acepta_los_que_existen(self):
        self.assertIn("en", self.textos.idiomas_disponibles())
        self.assertIn("Listo.", self.textos.catalogo("en"))
