"""Pruebas de organizar, duplicados, git, cachés, vigilar y la lista de archivados."""
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

try:
    from tests import _rutas
except ImportError:
    import _rutas
del _rutas
from zipeadito import archivados, caches, duplicados, gitinfo, organizar, util, vigilar


def _escribir(ruta, contenido=b"x" * 1000):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "wb") as f:
        f.write(contenido)


def _callado(f, *a, entradas=(), **kw):
    with mock.patch("builtins.input", side_effect=list(entradas)), redirect_stdout(io.StringIO()):
        return f(*a, **kw)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.raiz = os.path.join(self.tmp, "proyectos")
        os.makedirs(self.raiz)
        p = mock.patch.object(organizar, "CARPETA_MOVIMIENTOS", os.path.join(self.tmp, "movs"))
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(archivados, "RUTA", os.path.join(self.tmp, "archivados.json"))
        p.start()
        self.addCleanup(p.stop)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


class Organizar(Base):
    def _arbol(self):
        for d in ("TP1", "TP2", "tp-final", "web1", "web2", "fotos"):
            _escribir(os.path.join(self.raiz, d, "a.txt"))

    def test_plan_por_nombres_y_deshacer(self):
        self._arbol()
        plan, problemas = organizar.validar(organizar.plan_por_nombres(self.raiz), self.raiz)
        self.assertFalse(problemas)
        destinos = sorted(os.path.relpath(m.destino, self.raiz) for m in plan)
        self.assertEqual(destinos, ["TP/TP1", "TP/TP2", "TP/tp-final", "web/web1", "web/web2"])
        log = _callado(organizar.aplicar, plan, self.raiz, util.Preguntas(), entradas=["t"])
        self.assertTrue(os.path.isfile(os.path.join(self.raiz, "TP", "TP1", "a.txt")))
        self.assertFalse(os.path.exists(os.path.join(self.raiz, "TP1")))
        fallos = _callado(organizar.deshacer, log, util.Preguntas(), entradas=["s"])
        self.assertEqual(fallos, 0)
        self.assertEqual(sorted(os.listdir(self.raiz)), ["TP1", "TP2", "fotos", "tp-final", "web1", "web2"])
        self.assertTrue(os.path.exists(log + ".deshecho"))

    def test_validar_no_pisa_ni_sale(self):
        self._arbol()
        _escribir(os.path.join(self.raiz, "TP", "TP1", "otro.txt"))
        plan = [organizar.Movimiento(os.path.join(self.raiz, "TP1"), os.path.join(self.raiz, "TP", "TP1"), ""),
                organizar.Movimiento(os.path.join(self.raiz, "..", "afuera"), os.path.join(self.raiz, "x"), ""),
                organizar.Movimiento(os.path.join(self.raiz, "web1"), os.path.join(self.raiz, "web1", "web1"), "")]
        validos, problemas = organizar.validar(plan, self.raiz)
        self.assertEqual(validos, [])
        self.assertEqual(len(problemas), 3)

    def test_plan_desde_ia(self):
        self._arbol()
        res = {"items": [{"ruta": "web1", "carpeta_sugerida": "trabajo"},
                         {"ruta": "../../etc", "carpeta_sugerida": "x"}]}
        validos, problemas = organizar.validar(organizar.plan_desde_ia(self.raiz, res), self.raiz)
        self.assertEqual([os.path.relpath(m.destino, self.raiz) for m in validos], ["trabajo/web1"])
        self.assertEqual(len(problemas), 1)


class Duplicados(Base):
    def test_encuentra_y_enlaza(self):
        datos = os.urandom(300_000)
        for d in ("a", "b", "c"):
            _escribir(os.path.join(self.raiz, d, "copia.bin"), datos)
        _escribir(os.path.join(self.raiz, "c", "distinto.bin"), datos[:-1] + b"!")
        _escribir(os.path.join(self.raiz, "web", "node_modules", "copia.bin"), datos)  # se ignora
        grupos = duplicados.buscar(self.raiz, minimo=1000)
        self.assertEqual(len(grupos), 1)
        self.assertEqual(len(grupos[0]), 3)
        _callado(duplicados.resolver, grupos, self.raiz, util.Preguntas(), entradas=["e", ""])
        inodos = {os.stat(p).st_ino for p in grupos[0]}
        self.assertEqual(len(inodos), 1)
        self.assertEqual(duplicados.buscar(self.raiz, minimo=1000), [])

    def test_simular_no_toca(self):
        datos = os.urandom(5000)
        _escribir(os.path.join(self.raiz, "a", "x"), datos)
        _escribir(os.path.join(self.raiz, "b", "x"), datos)
        grupos = duplicados.buscar(self.raiz, minimo=1000)
        _callado(duplicados.resolver, grupos, self.raiz, util.Preguntas(simular=True))
        self.assertTrue(all(os.path.isfile(p) for p in grupos[0]))


@unittest.skipUnless(shutil.which("git"), "falta git")
class Git(Base):
    def _git(self, *a, cwd):
        subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", *a], cwd=cwd, check=True,
                       capture_output=True)

    def test_detecta_pendientes(self):
        origen = os.path.join(self.tmp, "origen.git")
        repo = os.path.join(self.raiz, "repo")
        os.makedirs(repo)
        subprocess.run(["git", "init", "-q", "--bare", origen], check=True)
        self._git("init", "-q", "-b", "main", cwd=repo)
        _escribir(os.path.join(repo, "a.py"), b"1")
        self._git("add", ".", cwd=repo)
        self._git("commit", "-qm", "uno", cwd=repo)
        self._git("remote", "add", "origin", origen, cwd=repo)
        self._git("push", "-q", "-u", "origin", "main", cwd=repo)
        self.assertTrue(gitinfo.revisar(repo).limpio)
        _escribir(os.path.join(repo, "b.py"), b"2")
        self._git("add", ".", cwd=repo)
        self._git("commit", "-qm", "dos", cwd=repo)
        _escribir(os.path.join(repo, "c.py"), b"3")
        e = gitinfo.revisar(repo)
        self.assertEqual(e.sin_commitear, 1)
        self.assertEqual(e.sin_pushear, {"main": 1})
        self.assertIn("sin pushear", e.resumen())
        self.assertIsNone(gitinfo.revisar(self.raiz))


class Varios(Base):
    def test_archivados(self):
        item = archivados.anotar("/home/f/TP1", "/home/f/TP1.tar.zst", "tar.zst", 100, 10)
        archivados.actualizar(item, remoto="gdrive:Zipeadito/TP1.tar.zst")
        self.assertEqual(archivados.buscar("TP1")[0]["remoto"], "gdrive:Zipeadito/TP1.tar.zst")
        archivados.anotar("/home/f/TP1", "/home/f/TP1.tar.zst", "tar.zst", 100, 9)
        self.assertEqual(len(archivados.cargar()), 1)

    def test_caches_vaciar_rutas(self):
        c = caches.Cache("prueba", [os.path.join(self.tmp, "cache")], vaciar_rutas=True)
        _escribir(os.path.join(self.tmp, "cache", "sub", "x"), os.urandom(10000))
        self.assertGreater(caches.medir(c)[0], 0)
        caches._vaciar(c)
        self.assertTrue(os.path.isdir(os.path.join(self.tmp, "cache")))
        self.assertEqual(os.listdir(os.path.join(self.tmp, "cache")), [])

    def test_vigilar_no_borra_y_avisa(self):
        antes = sorted(os.listdir(self.tmp))
        with redirect_stdout(io.StringIO()) as out:
            pasado = vigilar.revisar([self.tmp], tope=0)
        self.assertTrue(pasado)
        self.assertIn("no borré nada", out.getvalue())
        self.assertEqual(sorted(os.listdir(self.tmp)), antes)

    def test_aviso_programado_en_cada_sistema(self):
        from zipeadito import plataforma
        casos = {"linux": dict(ES_LINUX=True, ES_WINDOWS=False, ES_MAC=False, NOMBRE_SO="Linux"),
                 "windows": dict(ES_LINUX=False, ES_WINDOWS=True, ES_MAC=False, NOMBRE_SO="Windows"),
                 "mac": dict(ES_LINUX=False, ES_WINDOWS=False, ES_MAC=True, NOMBRE_SO="macOS")}
        for so, banderas in casos.items():
            with self.subTest(so=so), mock.patch.multiple(plataforma, **banderas), \
                    mock.patch("os.getuid", create=True, return_value=501):
                archivos, comandos = vigilar.plan_instalacion(75, ["~"], 6)
                lanzador = next(t for r, t in archivos.items() if r.endswith((".py", ".pyw")))
                self.assertNotIn("'~'", lanzador)
                self.assertIn("'75'", lanzador)
                self.assertTrue(comandos)
                self.assertIn(so != "linux" or "systemctl", [so != "linux" or c[0] for c in comandos])
                self.assertIn(vigilar.describir(75, ["~"], 6).split()[0], ("Voy",))
        with mock.patch.multiple(plataforma, **casos["windows"]):
            _, comandos = vigilar.plan_instalacion(80, ["~"], 6)
            self.assertEqual(comandos[0][:2], ["schtasks", "/Create"])
            self.assertIn("/MO", comandos[0])

    def test_lanzador_funciona(self):
        archivos, _ = vigilar.plan_instalacion(100.5, [self.tmp], 6)
        lanzador = next(r for r in archivos if r.endswith((".py", ".pyw")))
        ruta = os.path.join(self.tmp, "lanzador.py")
        with open(ruta, "w") as f:
            f.write(archivos[lanzador])
        r = subprocess.run([sys.executable, "-I", ruta], capture_output=True, text=True,
                           env={**os.environ, "HOME": self.tmp})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("tope 100.5%", r.stdout)

if __name__ == "__main__":
    unittest.main()
