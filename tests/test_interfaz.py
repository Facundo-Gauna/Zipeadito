"""Claves, guardado de la configuración y la interfaz gráfica (esta última solo si hay pantalla)."""
import gc
import os
import stat
import sys
import tempfile
import time
import unittest
from unittest import mock

try:
    from tests import _rutas
except ImportError:
    import _rutas
del _rutas
from zipeadito import config, plataforma, util
from zipeadito_ia import claves


class LlaveroFalso:
    def __init__(self):
        self.d = {}

    def set_password(self, s, n, v):
        self.d[(s, n)] = v

    def get_password(self, s, n):
        return self.d.get((s, n))

    def delete_password(self, s, n):
        self.d.pop((s, n), None)


class Claves(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.p = [mock.patch.object(plataforma, "carpeta_config", return_value=self.dir),
                  mock.patch.dict(os.environ, {}, clear=False)]
        for p in self.p:
            p.start()
        os.environ.pop("ANTHROPIC_API_KEY", None)

    def tearDown(self):
        for p in self.p:
            p.stop()

    def test_sin_llavero_pide_permiso_y_usa_archivo_privado(self):
        with mock.patch.object(claves, "_keyring", return_value=None):
            with self.assertRaises(RuntimeError):
                claves.guardar("anthropic", "sk-ant-prueba-123")
            self.assertIsNone(claves.leer("anthropic"))
            donde = claves.guardar("anthropic", "sk-ant-prueba-123", permitir_archivo=True)
            self.assertIn("archivo", donde)
            ruta = os.path.join(self.dir, "claves", "anthropic")
            if not plataforma.ES_WINDOWS:
                self.assertEqual(stat.S_IMODE(os.stat(ruta).st_mode), 0o600)
            self.assertEqual(claves.leer("anthropic"), "sk-ant-prueba-123")
            self.assertEqual(claves.origen("anthropic"), "archivo protegido")
            with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "de-entorno"}):
                self.assertEqual(claves.leer("anthropic"), "de-entorno")
            claves.borrar("anthropic")
            self.assertIsNone(claves.leer("anthropic"))

    def test_con_llavero_no_deja_archivo(self):
        kr = LlaveroFalso()
        with mock.patch.object(claves, "_keyring", return_value=None):
            claves.guardar("anthropic", "vieja", permitir_archivo=True)
        with mock.patch.object(claves, "_keyring", return_value=kr):
            self.assertEqual(claves.guardar("anthropic", "nueva"), "el llavero del sistema")
            self.assertFalse(os.path.exists(os.path.join(self.dir, "claves", "anthropic")))
            self.assertEqual(claves.leer("anthropic"), "nueva")
            self.assertEqual(claves.origen("anthropic"), "llavero del sistema")
        self.assertNotIn("nueva", claves.enmascarar("sk-ant-api03-abcdefghijklmnop"))

    def test_la_configuracion_nunca_guarda_claves(self):
        ruta = os.path.join(self.dir, "config.toml")
        cfg = config.cargar(ruta)
        cfg["drive"]["remoto"] = 'mi "drive"'
        cfg["excluir"] = ["C:\\Users\\Facu\\Juegos", "~/no tocar"]
        cfg["vigilar"]["tope"] = 85
        config.guardar(cfg, ruta)
        config.guardar(cfg, ruta)
        self.assertTrue(os.path.exists(ruta + ".bak"))
        de_nuevo = config.cargar(ruta)
        self.assertEqual(de_nuevo["drive"]["remoto"], 'mi "drive"')
        self.assertEqual(de_nuevo["excluir"], cfg["excluir"])
        self.assertEqual(de_nuevo["vigilar"]["tope"], 85)
        with open(ruta, encoding="utf-8") as f:
            self.assertNotIn("sk-ant", f.read())


def _hay_pantalla():
    try:
        import tkinter
    except ImportError:
        return False
    if sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
        return False
    try:
        tkinter.Tk().destroy()
        return True
    except tkinter.TclError:
        return False


@unittest.skipUnless(_hay_pantalla(), "sin Tkinter o sin pantalla")
class Interfaz(unittest.TestCase):
    def setUp(self):
        from zipeadito import vigilar  # que un disco casi lleno en la compu de prueba no abra el aviso del tope
        x = mock.patch.object(vigilar, "uso", return_value=(10, 100, 10.0))
        x.start()
        self.addCleanup(x.stop)

    def test_escanear_y_borrar_dependencias_con_confirmacion(self):
        import tkinter as tk
        from zipeadito_gui import app as gui
        base = tempfile.mkdtemp()
        p = os.path.join(base, "TP1")
        os.makedirs(os.path.join(p, "node_modules", "x"))
        with open(os.path.join(p, "package.json"), "w") as f:
            f.write("{}")
        with open(os.path.join(p, "node_modules", "x", "a.js"), "w") as f:
            f.write("x" * 5000)
        viejo = time.time() - 400 * 86400
        for d, _, fs in os.walk(p):
            for n in fs:
                os.utime(os.path.join(d, n), (viejo, viejo))

        raiz = tk.Tk()
        try:
            app = gui.App(raiz)
            app.carpeta.set(base)
            preguntas = []
            app.dialogo_opcion = lambda t, o, d: (preguntas.append(t), "u")[1]
            app.dialogo_si_no = lambda t, d: (preguntas.append(t), True)[1]

            def esperar(cond, t=20):
                fin = time.time() + t
                while time.time() < fin:
                    raiz.update()
                    time.sleep(0.02)
                    if cond():
                        return True
                return False

            def libre():
                return not app.hilo.is_alive() and not app.trabajando.cget("text") and app.cola.empty()

            app.escanear()
            self.assertTrue(esperar(lambda: app.arbol.get_children()))
            app.simular.set(True)  # simulando no pregunta ni borra
            app.arbol.selection_set(app.arbol.get_children()[0])
            app.limpiar_elegidos()
            self.assertTrue(esperar(libre))
            self.assertTrue(os.path.isdir(os.path.join(p, "node_modules")))
            self.assertEqual(preguntas, [])
            app.simular.set(False)
            app.arbol.selection_set(app.arbol.get_children()[0])
            app.limpiar_elegidos()
            self.assertTrue(esperar(lambda: not os.path.exists(os.path.join(p, "node_modules")) and libre()))
            self.assertEqual(len(preguntas), 2)
            self.assertIn("borrado", app.log.get("1.0", "end"))
        finally:
            util.INTERFAZ = None
            raiz.destroy()
            raiz = app = None
            gc.collect()  # que Tk se libere en este hilo y no en el de otra prueba




@unittest.skipUnless(_hay_pantalla(), "sin Tkinter o sin pantalla")
class TopeDeDisco(unittest.TestCase):
    def test_ofrece_comprimir_una_vez_y_pregunta_por_cada_proyecto(self):
        import tkinter as tk
        from zipeadito import archivados, vigilar
        from zipeadito_gui import app as gui
        base = tempfile.mkdtemp()
        p = os.path.join(base, "TP1")
        os.makedirs(os.path.join(p, "src"))
        with open(os.path.join(p, "package.json"), "w") as f:
            f.write("{}")
        with open(os.path.join(p, "src", "a.js"), "w") as f:
            f.write("console.log('hola');\n" * 2000)
        viejo = time.time() - 400 * 86400
        for d, _, fs in os.walk(p):
            for n in fs:
                os.utime(os.path.join(d, n), (viejo, viejo))
        parches = [mock.patch.object(vigilar, "uso", return_value=(90, 100, 90.0)),
                   mock.patch.object(archivados, "RUTA", os.path.join(base, "estado", "archivados.json")),
                   mock.patch.object(config, "RUTA_REGISTRO", os.path.join(base, "estado", "registro.log"))]
        for x in parches:
            x.start()
            self.addCleanup(x.stop)
        raiz = tk.Tk()
        try:
            app = gui.App(raiz)
            app.cfg["vigilar"]["buscar_en"] = base
            preguntas, opciones = [], []
            respuesta = {"si_no": False}
            app.dialogo_si_no = lambda t, d: (preguntas.append(t), respuesta["si_no"])[1]
            app.dialogo_opcion = lambda t, o, d: (opciones.append(t), "s")[1]

            def esperar(cond, t=20):
                fin = time.time() + t
                while time.time() < fin:
                    raiz.update()
                    time.sleep(0.02)
                    if cond():
                        return True
                return False

            def libre():
                return not (app.hilo and app.hilo.is_alive()) and not app.trabajando.cget("text") and app.cola.empty()

            def comprimidos():
                return [f for f in os.listdir(base) if f.startswith("TP1.")]

            # Al abrir con el disco pasado pregunta una sola vez; decir que no no hace nada
            self.assertTrue(esperar(lambda: preguntas, 5))
            self.assertIn("tope", preguntas[0])
            self.assertIn("Te pregunto por cada uno", preguntas[0])
            app.actualizar_discos()
            esperar(lambda: False, 0.8)
            self.assertEqual(len(preguntas), 1)
            self.assertFalse(app.hilo and app.hilo.is_alive())

            # En modo prueba lo dice y no comprime
            respuesta["si_no"] = True
            app.simular.set(True)
            app.comprimir_por_tope()
            self.assertIn("modo prueba", preguntas[-1])
            self.assertTrue(esperar(libre))
            self.assertEqual(comprimidos(), [])

            # De verdad: pregunta por el proyecto antes de comprimirlo
            app.simular.set(False)
            app.comprimir_por_tope()
            self.assertTrue(esperar(lambda: comprimidos() and libre()))
            self.assertTrue(any("¿Comprimir?" in t for t in opciones))
            self.assertTrue(os.path.isdir(p))  # el original queda
        finally:
            util.INTERFAZ = None
            raiz.destroy()
            raiz = app = None
            gc.collect()  # que Tk se libere en este hilo y no en el de otra prueba


if __name__ == "__main__":
    unittest.main()
