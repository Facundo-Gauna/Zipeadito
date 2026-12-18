"""Versión 0.6: pausar y seguir, ajustes que conservan comentarios y papelera de Mac con «Devolver»."""
import gc
import os
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
import unittest
from unittest import mock

try:
    from tests import _rutas
except ImportError:
    import _rutas
del _rutas
from zipeadito import archivado, config, plataforma, util
try:
    from tests.test_interfaz import _hay_pantalla
except ImportError:
    from test_interfaz import _hay_pantalla


class Pausa(unittest.TestCase):
    def tearDown(self):
        util.seguir()

    def test_punto_de_pausa_frena_y_sigue(self):
        pasos = []

        def trabajo():
            for i in range(40):
                util.punto_de_pausa()
                pasos.append(i)
                time.sleep(0.02)
        h = threading.Thread(target=trabajo)
        h.start()
        time.sleep(0.15)
        util.pausar()
        time.sleep(0.1)
        antes = len(pasos)
        time.sleep(0.5)
        self.assertEqual(len(pasos), antes, "siguió avanzando en pausa")
        self.assertTrue(h.is_alive())
        util.seguir()
        h.join(5)
        self.assertEqual(len(pasos), 40)

    def test_pausa_suspende_el_programa_y_sigue(self):
        d = tempfile.mkdtemp()
        cuenta = os.path.join(d, "cuenta")
        codigo = ("import time,sys\n"
                  "for n in range(100000):\n"
                  "    with open(sys.argv[1],'a') as f: f.write('x')\n"
                  "    time.sleep(0.01)\n")
        proc = subprocess.Popen([sys.executable, "-c", codigo, cuenta])
        caja = {}

        def trabajo():
            try:
                archivado._esperar(proc)
            except KeyboardInterrupt:
                caja["cortado"] = True
        h = threading.Thread(target=trabajo)
        h.start()

        def leer():
            try:
                return os.path.getsize(cuenta)
            except OSError:
                return 0
        fin = time.time() + 5
        while leer() < 5 and time.time() < fin:
            time.sleep(0.05)
        util.pausar()
        time.sleep(0.3)
        quieto = leer()
        time.sleep(0.6)
        self.assertLessEqual(leer() - quieto, 1, "el programa siguió corriendo en pausa")
        util.seguir()
        time.sleep(0.6)
        self.assertGreater(leer(), quieto + 5, "no volvió a correr después de «Seguir»")
        # Cancelar estando en pausa también corta el programa.
        util.pausar()
        import ctypes
        ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(h.ident), ctypes.py_object(KeyboardInterrupt))
        util.matar_procesos()
        util.seguir()
        h.join(5)
        self.assertTrue(caja.get("cortado"))
        self.assertIsNotNone(proc.poll())

    def test_correr_devuelve_salida(self):
        r = util.correr([sys.executable, "-c", "import sys; print('hola'); print('mal', file=sys.stderr)"],
                        capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(), "hola")
        self.assertEqual(r.stderr.strip(), "mal")


class AjustesConComentarios(unittest.TestCase):
    def setUp(self):
        self.ruta = os.path.join(tempfile.mkdtemp(), "config.toml")

    def test_guardar_conserva_comentarios_de_la_plantilla(self):
        config.crear_plantilla(self.ruta)
        cfg = config.cargar(self.ruta)
        cfg["grande"] = "1G"
        cfg["excluir"] = ['/a "b"', "c\\d"]
        cfg["ia"]["modelo"] = "modelo#raro"
        cfg["vigilar"]["tope"] = 90
        config.guardar(cfg, self.ruta)
        with open(self.ruta, encoding="utf-8") as f:
            texto = f.read()
        self.assertIn("# 30d, 6m, 1a", texto)
        self.assertIn("# % de uso del disco", texto)
        self.assertIn('grande = "1G"', texto)
        leido = config.cargar(self.ruta)
        self.assertEqual(leido["excluir"], ['/a "b"', "c\\d"])
        self.assertEqual(leido["ia"]["modelo"], "modelo#raro")
        self.assertEqual(leido["vigilar"]["tope"], 90)
        self.assertTrue(os.path.exists(self.ruta + ".bak"))

    def test_guardar_conserva_comentarios_propios_y_listas_largas(self):
        with open(self.ruta, "w", encoding="utf-8") as f:
            f.write("# mis notas\nexcluir = [\n  \"a\", # la a\n  \"b\",\n]  # no tocar\n\n"
                    "[drive]\nremoto = \"g\" # mi drive\nalgo_mio = 3\n")
        cfg = config.cargar(self.ruta)
        cfg["excluir"] = ["z"]
        cfg["drive"]["remoto"] = "h"
        config.guardar(cfg, self.ruta)
        with open(self.ruta, encoding="utf-8") as f:
            texto = f.read()
        self.assertTrue(texto.startswith("# mis notas\n"))
        self.assertIn('excluir = ["z"]  # no tocar', texto)
        self.assertIn('remoto = "h" # mi drive', texto)
        self.assertIn("algo_mio = 3", texto)
        datos = tomllib.loads(texto)
        self.assertEqual(datos["drive"]["carpeta"], "Zipeadito")  # lo que faltaba se agrega
        self.assertEqual(datos["sin_uso"], "6m")
        self.assertLess(texto.index("sin_uso"), texto.index("[drive]"))

    def test_archivo_roto_se_rehace(self):
        with open(self.ruta, "w", encoding="utf-8") as f:
            f.write("excluir = [ \"a\"\n")
        config.guardar(config._fusionar(config.DEFECTOS, {}), self.ruta)
        self.assertEqual(config.cargar(self.ruta)["formato"], "auto")


class PapeleraMac(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.archivo = os.path.join(self.dir, 'raro "nombre".txt')
        with open(self.archivo, "w") as f:
            f.write("x")

    def test_usa_el_finder_para_poder_devolver(self):
        llamadas = []

        def falso(cmd, **kw):
            llamadas.append(cmd)
            os.remove(self.archivo)
            return subprocess.CompletedProcess(cmd, 0, "", "")
        with mock.patch.object(plataforma, "ES_MAC", True), mock.patch.object(plataforma, "ES_LINUX", False), \
                mock.patch.object(plataforma.subprocess, "run", side_effect=falso):
            self.assertEqual(plataforma.a_papelera(self.archivo), "papelera")
        self.assertEqual(llamadas[0][0], "osascript")
        self.assertIn('raro \\"nombre\\".txt', llamadas[0][2])
        self.assertIn('tell application "Finder" to delete', llamadas[0][2])

    def test_sin_finder_prueba_nsfilemanager_y_despues_mueve(self):
        def falla(cmd, **kw):
            return subprocess.CompletedProcess(cmd, 1, "", "sin permiso")
        casa = tempfile.mkdtemp()
        os.makedirs(os.path.join(casa, ".Trash"))
        with mock.patch.object(plataforma, "ES_MAC", True), mock.patch.object(plataforma, "ES_LINUX", False), \
                mock.patch.object(plataforma, "CASA", casa), \
                mock.patch.object(plataforma.subprocess, "run", side_effect=falla), \
                mock.patch.object(plataforma, "_papelera_nsfilemanager", return_value=False) as ns, \
                mock.patch.dict(sys.modules, {"send2trash": None}):
            destino = plataforma.a_papelera(self.archivo)
        ns.assert_called_once()
        self.assertTrue(os.path.exists(destino))
        self.assertFalse(os.path.exists(self.archivo))


class AppSinPython(unittest.TestCase):
    """Cuando corre como app armada con PyInstaller no hay scripts .py ni pip."""

    def test_aviso_de_disco_llama_a_la_app(self):
        from zipeadito import vigilar
        with mock.patch.object(plataforma, "EMPAQUETADO", True), \
                mock.patch.object(vigilar.sys, "executable", "/apps/Zipeadito"), \
                mock.patch.object(vigilar.os, "getuid", return_value=501, create=True):
            for so in ("ES_WINDOWS", "ES_MAC", "ES_LINUX"):
                banderas = {b: b == so for b in ("ES_WINDOWS", "ES_MAC", "ES_LINUX")}
                with mock.patch.multiple(plataforma, **banderas):
                    archivos, comandos = vigilar.plan_instalacion(80, ["/"], 6)
                texto = " ".join(archivos.values()) + " ".join(" ".join(c) for c in comandos)
                self.assertIn("/apps/Zipeadito", texto, so)
                self.assertIn("vigilar", texto, so)
                self.assertFalse(any(r.endswith((".py", ".pyw")) for r in archivos), so)
                self.assertTrue(archivos, so)  # algo queda para saber que está activo

    def test_programas_no_ofrece_pip(self):
        from zipeadito import dependencias
        reqs = [r for r in dependencias.requisitos() if r.pip or r.componente]
        with mock.patch.object(plataforma, "EMPAQUETADO", True):
            pasos, no = dependencias.plan(reqs, tiene_terminal=False)
        self.assertEqual(pasos, [])
        self.assertEqual({r.clave for r, _ in no}, {r.clave for r in reqs})


@unittest.skipUnless(_hay_pantalla(), "sin Tkinter o sin pantalla")
class BotonPausa(unittest.TestCase):
    def setUp(self):
        from zipeadito import vigilar  # que un disco casi lleno en la compu de prueba no abra el aviso del tope
        x = mock.patch.object(vigilar, "uso", return_value=(10, 100, 10.0))
        x.start()
        self.addCleanup(x.stop)

    def test_pausar_seguir_y_cancelar(self):
        import tkinter as tk
        from zipeadito_gui import app as gui
        raiz = tk.Tk()
        try:
            app = gui.App(raiz)
            preguntas = []
            app.dialogo_si_no = lambda t, d: (preguntas.append(t), True)[1]
            pasos = []

            def trabajo():
                for i in range(1000):
                    util.punto_de_pausa()
                    pasos.append(i)
                    time.sleep(0.01)
            app.en_segundo_plano("probar", trabajo)

            def esperar(cond, t=10):
                fin = time.time() + t
                while time.time() < fin:
                    raiz.update()
                    time.sleep(0.02)
                    if cond():
                        return True
                return False
            self.assertTrue(esperar(lambda: len(pasos) > 3))
            app.pausar_o_seguir()
            self.assertEqual(app.pausa_btn.cget("text"), "Seguir")
            self.assertEqual(app.trabajando.cget("text"), "En pausa")
            esperar(lambda: False, 0.3)
            quieto = len(pasos)
            esperar(lambda: False, 0.4)
            self.assertLessEqual(len(pasos) - quieto, 1)
            app.pausar_o_seguir()
            self.assertEqual(app.pausa_btn.cget("text"), "Pausar")
            self.assertTrue(esperar(lambda: len(pasos) > quieto + 5))
            app.cancelar()
            self.assertEqual(len(preguntas), 1)
            self.assertTrue(esperar(lambda: not app.hilo.is_alive() and app.cola.empty()
                                    and not app.trabajando.cget("text")))
            self.assertLess(len(pasos), 1000)
            self.assertIn("Cancelado", app.log.get("1.0", "end"))
            self.assertFalse(util.en_pausa())
        finally:
            util.INTERFAZ = None
            util.seguir()
            raiz.destroy()
            raiz = app = None
            gc.collect()  # que Tk se libere en este hilo y no en el de otra prueba


if __name__ == "__main__":
    unittest.main()
