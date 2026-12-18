"""Pruebas: python -m unittest discover -s tests"""
import os
import shutil
import subprocess
import tempfile
import time
import unittest

try:
    from tests import _rutas
except ImportError:
    import _rutas
del _rutas
from zipeadito import archivado, borrar, escaneo, util

VIEJO = time.time() - 400 * 86400


def _escribir(ruta, contenido=b"x" * 1000):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "wb") as f:
        f.write(contenido)


def _envejecer(raiz):
    for r, ds, fs in os.walk(raiz):
        for n in ds + fs:
            os.utime(os.path.join(r, n), (VIEJO, VIEJO), follow_symlinks=False)
    os.utime(raiz, (VIEJO, VIEJO))


class Pruebas(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.raiz = os.path.join(self.tmp, "Facundo")
        tp1 = os.path.join(self.raiz, "facultad", "TP1")
        _escribir(os.path.join(tp1, "requirements.txt"), b"numpy\n")
        _escribir(os.path.join(tp1, "main.py"), b"print('hola')\n" * 500)
        _escribir(os.path.join(tp1, ".venv", "pyvenv.cfg"), b"home=/usr\n")
        _escribir(os.path.join(tp1, ".venv", "lib", "x.so"), os.urandom(50000))
        _escribir(os.path.join(tp1, "datos", "foto.jpg"), os.urandom(20000))
        os.symlink("main.py", os.path.join(tp1, "enlace.py"))
        _escribir(os.path.join(self.raiz, "web", "package.json"), b"{}")
        _escribir(os.path.join(self.raiz, "web", "node_modules", "a", "i.js"), b"1" * 3000)
        _escribir(os.path.join(self.raiz, "web", "src", "venv", "nota.txt"), b"no es un venv")
        _escribir(os.path.join(self.raiz, "suelto", "pelicula.mkv"), os.urandom(200000))
        _envejecer(tp1)
        self.tp1 = tp1

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_escaneo(self):
        inv = escaneo.escanear(self.raiz, umbral_grande=100000, progreso=False)
        nombres = {p.nombre: p for p in inv.proyectos}
        self.assertEqual(set(nombres), {"TP1", "web"})
        deps = {os.path.basename(d.ruta) for d in inv.todas_las_dependencias()}
        self.assertEqual(deps, {".venv", "node_modules"})  # src/venv sin pyvenv.cfg no cuenta
        self.assertLess(nombres["TP1"].ultimo_uso, time.time() - 300 * 86400)
        self.assertEqual([os.path.basename(g.ruta) for g in inv.grandes], ["pelicula.mkv"])

    def test_comprimir_y_restaurar_todos_los_formatos(self):
        excl = {os.path.join(self.tp1, ".venv")}
        for fmt in archivado.FORMATOS:
            if fmt == "tar.zst" and not util.hay("zstd") or fmt == "7z" and not util.hay("7z"):
                continue
            with self.subTest(fmt=fmt):
                dest = os.path.join(self.tmp, "out-" + fmt)
                plan = archivado.Plan(fmt, "rapido", "prueba")
                final = archivado.comprimir(self.tp1, dest, plan, excl)
                self.assertTrue(final.endswith("TP1." + fmt))
                self.assertFalse(any(n.endswith(".partial") for n in os.listdir(dest)))
                restaurado = os.path.join(self.tmp, "rest-" + fmt)
                archivado.extraer(final, restaurado)
                with open(os.path.join(restaurado, "TP1", "main.py"), "rb") as f:
                    self.assertEqual(f.read(), b"print('hola')\n" * 500)
                self.assertFalse(os.path.exists(os.path.join(restaurado, "TP1", ".venv")))
                with self.assertRaises(FileExistsError):
                    archivado.comprimir(self.tp1, dest, plan, excl)

    @unittest.skipIf(archivado._zstd_py is None, "hace falta Python 3.14+")
    def test_tar_zst_sin_programas_externos(self):
        """Como en Windows o Mac sin GNU tar ni zstd: todo con la biblioteca de Python."""
        from unittest import mock
        excl = {os.path.join(self.tp1, ".venv")}
        with mock.patch.object(archivado, "_tar_zstd_cli", return_value=None), \
                mock.patch.object(archivado, "hay", return_value=None), \
                mock.patch.object(archivado.plataforma, "tar_gnu", return_value=None):
            for nivel in ("rapido", "alto"):
                dest = os.path.join(self.tmp, "py-" + nivel)
                final = archivado.comprimir(self.tp1, dest, archivado.Plan("tar.zst", nivel, ""), excl)
                restaurado = os.path.join(self.tmp, "rest-py-" + nivel)
                archivado.extraer(final, restaurado)
                with open(os.path.join(restaurado, "TP1", "main.py"), "rb") as f:
                    self.assertEqual(f.read(), b"print('hola')\n" * 500)
                self.assertTrue(os.path.islink(os.path.join(restaurado, "TP1", "enlace.py")))
                with self.assertRaises(FileExistsError):
                    archivado.extraer(final, restaurado)
        if util.hay("zstd"):  # lo que hace Python lo abre el zstd de siempre
            r = subprocess.run(["zstd", "-t", "-q", "--long=27", final])
            self.assertEqual(r.returncode, 0)

    def test_verificacion_detecta_diferencias(self):
        padre = os.path.dirname(self.tp1)
        entradas = archivado.listar(self.tp1)
        salida = os.path.join(self.tmp, "a.tar.xz")
        archivado._crear(padre, entradas, salida, archivado.Plan("tar.xz", "rapido", ""))
        archivado.verificar(salida, padre, entradas, "tar.xz")
        _escribir(os.path.join(self.tp1, "main.py"), b"cambiado" * 875)  # mismo tamaño, otro contenido
        with self.assertRaises(RuntimeError):
            archivado.verificar(salida, padre, archivado.listar(self.tp1), "tar.xz")

    def test_elige_formato_por_contenido(self):
        if not util.hay("zstd"):
            self.skipTest("sin zstd")
        medios = os.path.join(self.raiz, "suelto")
        plan = archivado.elegir(medios, archivado.listar(medios))
        self.assertEqual((plan.formato, plan.nivel), ("tar.zst", "rapido"))
        plan = archivado.elegir(self.tp1, archivado.listar(self.tp1, {os.path.join(self.tp1, ".venv")}))
        self.assertEqual(plan.nivel, "alto")
        self.assertEqual(archivado.elegir(self.tp1, archivado.listar(self.tp1), para_windows=True).formato,
                         "7z" if util.hay("7z") else "zip")

    def test_rutas_protegidas(self):
        # Solo la comprobación previa; no se intenta borrar nada.
        for ruta in ("/", os.path.expanduser("~"), "/usr"):
            with self.assertRaises(PermissionError):
                borrar._comprobar(ruta)

    def test_papelera(self):
        os.environ["XDG_DATA_HOME"] = os.path.join(self.tmp, "share")
        destino = borrar.a_papelera(os.path.join(self.raiz, "suelto", "pelicula.mkv"))
        self.assertTrue(os.path.exists(destino))
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "share", "Trash", "info", "pelicula.mkv.trashinfo")))

    def test_parseos(self):
        self.assertEqual(util.parse_tamano("500M"), 500 * 1024**2)
        self.assertEqual(util.parse_tamano("1.5g"), int(1.5 * 1024**3))
        self.assertEqual(util.parse_edad("6m"), 180 * 86400)
        self.assertEqual(util.parse_edad("1a"), 365 * 86400)


if __name__ == "__main__":
    unittest.main()
