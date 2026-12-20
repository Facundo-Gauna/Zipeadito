"""Interfaz en inglés: catálogo completo, traducción de frases y que la terminal y la ventana la usen."""
import contextlib
import importlib.util
import io
import os
import re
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
from zipeadito import cli, config, idiomas, util
from zipeadito.idiomas.en import FRASES

_RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _textos():
    spec = importlib.util.spec_from_file_location("textos", os.path.join(_RAIZ, "herramientas", "textos.py"))
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def _huecos(t: str) -> int:
    return len(re.findall(r"(?<!\{)\{\d*\}(?!\})", t))


class EnIngles(unittest.TestCase):
    def setUp(self):
        idiomas.activar("en")
        self.addCleanup(idiomas.activar, "es")


class Catalogo(unittest.TestCase):
    def test_no_falta_traducir_nada_de_lo_que_se_muestra(self):
        self.assertEqual(_textos().faltan("en"), {})

    def test_cada_traduccion_tiene_los_mismos_huecos(self):
        for es, en in FRASES.items():
            if en:
                self.assertEqual(_huecos(es), _huecos(en), f"{es!r} -> {en!r}")


class Traducir(EnIngles):
    def test_frases(self):
        casos = {
            "TP1  3 MB, último cambio hace 2 meses": "TP1  3 MB, last changed 2 months ago",
            "hace 3 días": "3 days ago",
            "6 meses": "6 months",
            "Sí a todas": "Yes to all",
            "ANALIZAR": "ANALYZE",
            "¿Limpiar uv? (uv cache clean)": "Clean uv? (uv cache clean)",
            "Voy a mandar nombres de carpetas, tipos, tamaños, fechas y extensiones, y el comienzo de cada "
            "README (4 proyectos) a tu Ollama local.":
                "I'll send folder names, types, sizes, dates and extensions, and the beginning of each "
                "README (4 projects) to your local Ollama.",
        }
        for es, en in casos.items():
            self.assertEqual(idiomas.traducir(es), en)

    def test_respeta_colores_espacios_y_renglones(self):
        t = "\x1b[33minactivo\x1b[0m\n  Listo.\n"
        self.assertEqual(idiomas.traducir(t), "\x1b[33minactive\x1b[0m\n  Done.\n")

    def test_no_toca_rutas_ni_lo_que_no_conoce(self):
        for t in ("/home/facu/fotos de viaje/archivos temporales", "TP1", "C:\\Users\\facu\\Descargas", "uv"):
            self.assertEqual(idiomas.traducir(t, pedazos=False), t)
        self.assertEqual(idiomas.traducir("/home/facu/Facultad/TP1"), "/home/facu/Facultad/TP1")

    def test_en_espanol_no_cambia_nada(self):
        idiomas.activar("es")
        self.assertEqual(idiomas.traducir("hace 3 días"), "hace 3 días")


class Detectar(unittest.TestCase):
    def test_orden(self):
        # English first: the system locale no longer picks Spanish; only the setting or ZIPEADITO_IDIOMA do.
        casos = [({"LANG": "en_US.UTF-8"}, None, "en"), ({"LANG": "es_AR.UTF-8"}, None, "en"),
                 ({"LANG": "en_US.UTF-8"}, "es", "es"), ({"LANG": "es_AR.UTF-8"}, "en", "en"),
                 ({"LANG": "es_AR.UTF-8", "ZIPEADITO_IDIOMA": "en"}, "es", "en"),
                 ({"LANG": "C"}, "auto", "en"), ({}, None, "en"), ({"LC_ALL": "fr_FR.UTF-8"}, "auto", "en")]
        for env, preferido, esperado in casos:
            limpio = {k: v for k, v in os.environ.items()
                      if k not in ("ZIPEADITO_IDIOMA", "LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE")}
            limpio.update(env)
            with mock.patch.dict(os.environ, limpio, clear=True), \
                    mock.patch("locale.getlocale", return_value=(None, None)):
                self.assertEqual(idiomas.detectar(preferido), esperado, (env, preferido))

    def test_configuracion_por_defecto(self):
        self.assertEqual(config.DEFECTOS["idioma"], "auto")
        self.assertIn('idioma = "auto"', config.PLANTILLA)


class Terminal(unittest.TestCase):
    def setUp(self):
        self.addCleanup(idiomas.activar, "es")
        self.base = tempfile.mkdtemp()
        p = os.path.join(self.base, "TP1", "node_modules", "x")
        os.makedirs(p)
        with open(os.path.join(self.base, "TP1", "package.json"), "w") as f:
            f.write("{}")
        with open(os.path.join(p, "a.js"), "w") as f:
            f.write("x" * 5000)
        viejo = time.time() - 400 * 86400
        for d, _, fs in os.walk(os.path.join(self.base, "TP1")):
            for n in fs:
                os.utime(os.path.join(d, n), (viejo, viejo))
        self.cfg = os.path.join(self.base, "config.toml")

    def correr(self, *argv, entrada=""):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), mock.patch("builtins.input", side_effect=entrada.splitlines() or EOFError):
            try:
                codigo = cli.main(["--config", self.cfg, *argv])
            except SystemExit as e:
                codigo = e.code
        return codigo, out.getvalue()

    def test_escanear_en_ingles(self):
        codigo, salida = self.correr("--idioma", "en", "escanear", self.base)
        self.assertEqual(codigo, 0)
        self.assertIn("Projects: 1 (1 unchanged for more than 6 months)", salida)
        self.assertIn("inactive", salida)
        self.assertNotIn("Proyectos", salida)

    def test_ayuda_en_ingles(self):
        codigo, salida = self.correr("--idioma", "en", "--help")
        self.assertEqual(codigo, 0)
        self.assertIn("Frees space: cleans old dependencies", salida)

    def test_idioma_desde_la_configuracion(self):
        with open(self.cfg, "w") as f:
            f.write('idioma = "en"\n')
        with mock.patch.dict(os.environ, {"ZIPEADITO_IDIOMA": ""}):
            _, salida = self.correr("escanear", self.base)
        self.assertIn("Projects:", salida)

    def test_sigue_en_espanol_por_defecto(self):
        _, salida = self.correr("escanear", self.base)
        self.assertIn("Proyectos: 1", salida)

    def test_preguntas_en_ingles(self):
        idiomas.activar("en")
        vistos = []
        with mock.patch("builtins.input", side_effect=lambda t: (vistos.append(t), "y")[1]):
            self.assertTrue(util.Preguntas().si_no("¿Limpiar uv? (uv cache clean)"))
        self.assertEqual(vistos, ["Clean uv? (uv cache clean) [y/N] "])
        with mock.patch("builtins.input", side_effect=lambda t: (vistos.append(t), "")[1]):
            r = util.Preguntas().opcion("¿Comprimir?", {"s": "sí", "n": "no", "t": "sí a todas"}, "n")
        self.assertEqual(r, "n")
        self.assertIn("[s] yes / [N] no / [t] yes to all", vistos[-1])


class IAEnIngles(EnIngles):
    def test_le_pide_al_modelo_que_escriba_en_ingles(self):
        from zipeadito_ia import INSTRUCCIONES, instrucciones
        self.assertIn("English", instrucciones())
        self.assertIn('"accion"', instrucciones())
        idiomas.activar("es")
        self.assertEqual(instrucciones(), INSTRUCCIONES)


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
class VentanaEnIngles(unittest.TestCase):
    def test_textos_de_la_ventana(self):
        import gc
        import tkinter as tk
        from tkinter import ttk
        from zipeadito import vigilar
        from zipeadito_gui import app as gui
        self.addCleanup(idiomas.activar, "es")
        parches = [mock.patch.object(vigilar, "uso", return_value=(10, 100, 10.0)),
                   mock.patch.dict(os.environ, {"ZIPEADITO_IDIOMA": "en"})]
        for x in parches:
            x.start()
            self.addCleanup(x.stop)
        raiz = tk.Tk()
        try:
            app = gui.App(raiz)
            raiz.update()
            self.assertEqual(idiomas.ACTUAL, "en")
            self.assertTrue(raiz.title().startswith("Zipeadito"))

            def textos(w):
                out = []
                for h in w.winfo_children():
                    try:
                        out.append(str(h.cget("text")))
                    except tk.TclError:
                        pass
                    out.extend(textos(h))
                return out
            vistos = textos(raiz)
            for esperado in ("Analyze", "Folder to check", "Hide log", "Pause"):
                self.assertIn(esperado, vistos)
            for espanol in ("Analizar", "Carpeta a revisar", "Pausar"):
                self.assertNotIn(espanol, vistos)
            self.assertIn("6 months", app.sin_uso["values"])
            self.assertEqual(app.edad(), app.cfg["sin_uso"])
            app.escribir("Configuración guardada en /tmp/x\n")
            self.assertIn("Settings saved to /tmp/x", app.log.get("1.0", "end"))
            # los botones de las preguntas también
            botones = []
            viejo = ttk.Button.__init__

            def anotar(self, *a, **k):
                viejo(self, *a, **k)
                botones.append(str(self.cget("text")))
            with mock.patch.object(ttk.Button, "__init__", anotar), \
                    mock.patch.object(app, "_centrar_y_esperar", lambda v: v.destroy()):
                app.dialogo_si_no("¿Sigo?", False)
            self.assertEqual(botones, ["Yes", "No"])
        finally:
            raiz.destroy()
            raiz = app = None
            gc.collect()


if __name__ == "__main__":
    unittest.main()
