"""Lo que se corrigió en la revisión completa (0.5): reglas más estrictas, listas de paquetes,
papelera del mismo disco, progreso del escaneo y «Detener» que corta los programas."""
import ctypes
import io
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout
from unittest import mock

try:
    from tests import _rutas
except ImportError:
    import _rutas
del _rutas
from zipeadito import archivado, borrar, escaneo, limpieza, plataforma, util


def _escribir(ruta, datos=b"x" * 100):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "wb") as f:
        f.write(datos if isinstance(datos, bytes) else datos.encode())


class Base(unittest.TestCase):
    def setUp(self):
        self.raiz = tempfile.mkdtemp()

    def escanear(self, **kw):
        return escaneo.Escaner(progreso=False, **kw).escanear(self.raiz)


class Reglas(Base):
    def test_node_modules_sin_package_json_no_se_toca(self):
        _escribir(os.path.join(self.raiz, "npm-global", "lib", "node_modules", "tsc", "index.js"))
        _escribir(os.path.join(self.raiz, "web", "package.json"), "{}")
        _escribir(os.path.join(self.raiz, "web", "node_modules", "x", "a.js"))
        rutas = [d.ruta for d in self.escanear().todas_las_dependencias()]
        self.assertEqual(rutas, [os.path.join(os.path.realpath(self.raiz), "web", "node_modules")])

    def test_gradle_global_no_es_cache_de_proyecto(self):
        _escribir(os.path.join(self.raiz, ".gradle", "gradle.properties"), "firma=secreta")
        _escribir(os.path.join(self.raiz, "app", "build.gradle"), "")
        _escribir(os.path.join(self.raiz, "app", ".gradle", "8.0", "x.bin"))
        rutas = [os.path.relpath(d.ruta, os.path.realpath(self.raiz)) for d in self.escanear().todas_las_dependencias()]
        self.assertEqual(rutas, [os.path.join("app", ".gradle")])

    def test_dist_avisa_antes_de_borrar(self):
        _escribir(os.path.join(self.raiz, "web", "package.json"), "{}")
        _escribir(os.path.join(self.raiz, "web", "package-lock.json"), "{}")
        _escribir(os.path.join(self.raiz, "web", "dist", "app.js"))
        dep = self.escanear().todas_las_dependencias()[0]
        self.assertTrue(any("compil" in a for a in limpieza.avisos(dep)))

    def test_papelera_de_otro_disco_se_ignora(self):
        _escribir(os.path.join(self.raiz, ".Trash-1001", "files", "p", "package.json"), "{}")
        self.assertEqual(self.escanear().proyectos, [])


class ListaDePaquetes(Base):
    def _venv(self, con_requirements=False):
        p = os.path.join(self.raiz, "tp1")
        _escribir(os.path.join(p, "main.py"), "print(1)")
        _escribir(os.path.join(p, ".venv", "pyvenv.cfg"), "home = /usr/bin")
        sp = os.path.join(p, ".venv", "lib", "python3.13", "site-packages")
        for nombre in ("requests-2.32.3.dist-info", "numpy-2.1.0.dist-info", "pip-24.0.dist-info"):
            _escribir(os.path.join(sp, nombre, "METADATA"), "x")
        if con_requirements:
            _escribir(os.path.join(p, "requirements.txt"), "requests\n")
        return p

    def test_sin_requirements_anota_antes_de_borrar(self):
        p = self._venv()
        inv = self.escanear()
        deps = inv.todas_las_dependencias()
        self.assertTrue(limpieza.falta_receta(deps[0]))
        preg = util.Preguntas()
        with mock.patch.object(preg, "opcion", return_value="t"), redirect_stdout(io.StringIO()):
            limpieza.limpiar_dependencias(deps, inv, preg)
        self.assertFalse(os.path.exists(os.path.join(p, ".venv")))
        with open(os.path.join(p, "zipeadito-paquetes-venv.txt"), encoding="utf-8") as f:
            texto = f.read()
        self.assertIn("numpy==2.1.0", texto)
        self.assertIn("requests==2.32.3", texto)
        self.assertNotIn("pip==", texto)

    def test_con_requirements_no_hace_falta(self):
        self._venv(con_requirements=True)
        self.assertIsNone(limpieza.falta_receta(self.escanear().todas_las_dependencias()[0]))

    def test_node_sin_lockfile_anota_versiones(self):
        p = os.path.join(self.raiz, "web")
        _escribir(os.path.join(p, "package.json"), "{}")
        _escribir(os.path.join(p, "node_modules", "react", "package.json"), '{"version": "18.3.1"}')
        _escribir(os.path.join(p, "node_modules", "@types", "node", "package.json"), '{"version": "22.0.0"}')
        dep = self.escanear().todas_las_dependencias()[0]
        self.assertIn("lockfile", limpieza.falta_receta(dep))
        lista = limpieza.anotar_paquetes(dep)
        with open(lista, encoding="utf-8") as f:
            texto = f.read()
        self.assertIn("react@18.3.1", texto)
        self.assertIn("@types/node@22.0.0", texto)
        self.assertNotEqual(limpieza.anotar_paquetes(dep), lista)  # nunca pisa la anterior


@unittest.skipUnless(plataforma.ES_LINUX, "papelera XDG: solo Linux")
class PapeleraLinux(Base):
    def test_mismo_disco_usa_la_papelera_personal(self):
        datos = os.path.join(self.raiz, "datos")
        archivo = os.path.join(self.raiz, "trabajo", "viejo.iso")
        _escribir(archivo)
        with mock.patch.dict(os.environ, {"XDG_DATA_HOME": datos}):
            destino = borrar.a_papelera(archivo)
        self.assertTrue(destino.startswith(os.path.join(datos, "Trash", "files")))
        with open(os.path.join(datos, "Trash", "info", "viejo.iso.trashinfo"), encoding="utf-8") as f:
            self.assertIn("Path=" + os.path.realpath(archivo).replace(" ", "%20"), f.read())

    def test_otro_disco_usa_la_papelera_de_ese_disco(self):
        disco = os.path.join(self.raiz, "disco")
        archivo = os.path.join(disco, "pelis", "a b.mkv")
        _escribir(archivo)
        st_real = os.stat
        otra = os.path.join(self.raiz, "casa")
        os.makedirs(otra)

        def stat_falso(ruta, *a, **k):
            r = st_real(ruta, *a, **k)
            if ruta == otra:  # la carpeta personal "está" en otro disco
                return os.stat_result((r.st_mode, r.st_ino, r.st_dev + 1, *tuple(r)[3:]))
            return r
        with mock.patch.object(borrar, "_existente", return_value=otra), \
                mock.patch.object(borrar.os, "stat", side_effect=stat_falso), \
                mock.patch.object(borrar, "_punto_de_montaje", return_value=disco):
            destino = borrar.a_papelera(archivo)
        uid = os.getuid()
        self.assertTrue(destino.startswith(os.path.join(disco, f".Trash-{uid}", "files")))
        with open(os.path.join(disco, f".Trash-{uid}", "info", "a b.mkv.trashinfo"), encoding="utf-8") as f:
            self.assertIn("Path=pelis/a%20b.mkv", f.read())  # relativa al disco, como pide el estándar


class Escaneo(Base):
    def test_avisa_el_progreso(self):
        for i in range(30):
            _escribir(os.path.join(self.raiz, f"c{i}", "a.txt"))
        llamadas = []
        self.escanear(al_avanzar=lambda r, n, b: llamadas.append((r, n, b)))
        self.assertTrue(llamadas)
        self.assertEqual(llamadas[-1][1], 30)

    def test_saltea_carpetas_del_sistema(self):
        sistema = os.path.join(os.path.realpath(self.raiz), "AppData")
        _escribir(os.path.join(sistema, "Local", "x", "package.json"), "{}")
        _escribir(os.path.join(self.raiz, "tp", "package.json"), "{}")
        with mock.patch.object(plataforma, "carpetas_de_sistema", return_value=[sistema]):
            nombres = [p.nombre for p in self.escanear().proyectos]
            self.assertEqual(nombres, ["tp"])
            # si la pedís vos como raíz, sí la recorre
            inv = escaneo.Escaner(progreso=False).escanear(sistema)
            self.assertEqual([p.nombre for p in inv.proyectos], ["x"])


class Textos(unittest.TestCase):
    def test_edad_legible(self):
        self.assertEqual(util.edad_texto("6m"), "6 meses")
        self.assertEqual(util.edad_texto("1a"), "1 año")
        self.assertEqual(util.edad_texto("2s"), "2 semanas")


class Programas(unittest.TestCase):
    def test_la_salida_de_un_programa_llega_a_la_ventana(self):
        salida = io.StringIO()
        with redirect_stdout(salida):
            codigo = util.correr_mostrando([sys.executable, "-c", "print('subiendo 50%')"])
        self.assertEqual(codigo, 0)
        self.assertIn("subiendo 50%", salida.getvalue())

    def test_detener_corta_el_programa(self):
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        caja = {}

        def trabajo():
            try:
                archivado._esperar(proc)
            except KeyboardInterrupt:
                caja["cortado"] = True
        h = threading.Thread(target=trabajo)
        h.start()
        time.sleep(0.3)
        ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(h.ident), ctypes.py_object(KeyboardInterrupt))
        h.join(5)
        self.assertTrue(caja.get("cortado"))
        self.assertIsNotNone(proc.poll())


class NombreNuevo(unittest.TestCase):
    """Al pasar de «compresor» a Zipeadito no se pierden los ajustes ni la lista de comprimidos."""

    def test_copia_la_carpeta_vieja_una_vez(self):
        with tempfile.TemporaryDirectory() as base:
            _escribir(os.path.join(base, "compresor", "archivados.json"), b"[1]")
            nueva = plataforma._con_lo_viejo(base)
            self.assertEqual(nueva, os.path.join(base, "zipeadito"))
            with open(os.path.join(nueva, "archivados.json"), "rb") as f:
                self.assertEqual(f.read(), b"[1]")
            self.assertTrue(os.path.isfile(os.path.join(base, "compresor", "archivados.json")))  # la vieja queda
            _escribir(os.path.join(nueva, "archivados.json"), b"[2]")
            plataforma._con_lo_viejo(base)  # ya existe: no la pisa
            with open(os.path.join(nueva, "archivados.json"), "rb") as f:
                self.assertEqual(f.read(), b"[2]")

    def test_sin_carpeta_vieja_no_crea_nada(self):
        with tempfile.TemporaryDirectory() as base:
            nueva = plataforma._con_lo_viejo(base)
            self.assertFalse(os.path.exists(nueva))


if __name__ == "__main__":
    unittest.main()
