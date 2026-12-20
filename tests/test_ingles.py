"""S11: inglés primero. Comandos y opciones en inglés, los nombres en español siguen andando como
alias ocultos, el idioma por defecto es inglés y el aviso de disco instalado usa el comando nuevo."""
import ast
import contextlib
import io
import os
import re
import shutil
import tempfile
import unittest
from unittest import mock

try:
    from tests import _rutas  # noqa: F401
except ImportError:
    import _rutas  # noqa: F401

from zipeadito import cli, config, idiomas, pacman, plataforma, vigilar

RAIZ_REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
APP_GUI = os.path.join(RAIZ_REPO, "paquetes", "zipeadito-gui", "zipeadito_gui", "app.py")
VARIABLES_IDIOMA = ("ZIPEADITO_IDIOMA", "LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE")
COMANDOS_VIEJOS = tuple(cli.COMANDOS_ES)
OPCIONES_VIEJAS = tuple(cli.OPCIONES_ES)
FILAS = [["2025-01-02 10:00:00", "papelera", "/tmp/x", "2048", "~/.local/share/Trash"]]


def _entorno(**extra):
    """Entorno sin ninguna pista de idioma, más lo que se pida."""
    limpio = {k: v for k, v in os.environ.items() if k not in VARIABLES_IDIOMA}
    limpio.update(extra)
    return mock.patch.dict(os.environ, limpio, clear=True)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.addCleanup(idiomas.activar, "es")
        self.cfg = os.path.join(self.tmp, "config.toml")
        self.sin_config = self.cfg  # no existe: valen los valores por defecto
        for objeto, nombre, valor in ((config, "RUTA_REGISTRO", os.path.join(self.tmp, "registro.log")),
                                      (config, "RUTA_CONFIG", self.cfg)):
            p = mock.patch.object(objeto, nombre, valor)
            p.start()
            self.addCleanup(p.stop)

    def correr(self, *argv, idioma="en", cfg=True):
        env = {"ZIPEADITO_IDIOMA": idioma} if idioma else {}
        with _entorno(**env), mock.patch("builtins.input", side_effect=AssertionError("no debería preguntar")), \
                contextlib.redirect_stdout(io.StringIO()) as salida:
            codigo = cli.main((["--config", self.cfg] if cfg else []) + list(argv))
        return codigo, salida.getvalue()


class ComandosEnIngles(Base):
    def test_history(self):
        with mock.patch.object(config, "leer_registro", return_value=FILAS):
            codigo, salida = self.correr("history", "-n", "5")
        self.assertEqual(codigo, 0)
        self.assertIn("/tmp/x", salida)
        self.assertIn("papelera", salida)

    def test_history_vacio_sale_en_ingles(self):
        with mock.patch.object(config, "leer_registro", return_value=[]):
            codigo, salida = self.correr("history")
        self.assertEqual(codigo, 0)
        self.assertIn("Nothing logged yet in", salida)

    def test_explore_dry_run(self):
        with mock.patch.object(cli.explorar, "explorar", return_value=0) as ex:
            codigo, _ = self.correr("explore", self.tmp, "-n", "7", "--permanent", "--dry-run")
        self.assertEqual(codigo, 0)
        (ruta, preg), kw = ex.call_args
        self.assertEqual(ruta, self.tmp)
        self.assertTrue(preg.simular)
        self.assertEqual((kw["n"], kw["definitivo"]), (7, True))

    def test_packages_con_pacman_simulado(self):
        filas = [("alfa", 9 * 2 ** 20, True, False), ("beta", 2 ** 20, False, False)]
        with mock.patch.object(pacman, "disponible", return_value=True), \
                mock.patch.object(pacman, "listar", return_value=filas), \
                mock.patch.object(pacman, "pacnew", return_value=[]):
            codigo, salida = self.correr("packages", "-n", "1", "--explicit")
        self.assertEqual(codigo, 0)
        self.assertIn("alfa", salida)
        self.assertNotIn("beta", salida)
        self.assertIn("Packages by installed size", salida)

    def test_packages_sin_pacman(self):
        with mock.patch.object(pacman, "disponible", return_value=False):
            codigo, salida = self.correr("packages")
        self.assertEqual(codigo, 1)
        self.assertIn("pacman", salida)

    def test_scan_json(self):
        carpeta = os.path.join(self.tmp, "datos")
        os.makedirs(carpeta)
        with open(os.path.join(carpeta, "a.txt"), "w") as f:
            f.write("x" * 100)
        codigo, salida = self.correr("scan", carpeta, "--json", "--big", "1G", "--unused-for", "30d", "--hidden")
        self.assertEqual(codigo, 0)
        import json
        self.assertEqual(json.loads(salida)["raiz"], os.path.realpath(carpeta))

    def test_opciones_ingles_llegan_a_los_mismos_destinos(self):
        a = cli.construir_parser().parse_args(
            ["compress", "x", "--format", "zip", "--level", "alto", "--dest", "d", "--with-deps", "--folders",
             "--delete-original", "--upload", "--remote", "gd", "--drive-folder", "Z", "--dry-run",
             "--unused-for", "1a", "--hidden"])
        self.assertEqual((a.formato, a.nivel, a.destino, a.con_dependencias, a.carpetas, a.borrar_original),
                         ("zip", "alto", "d", True, True, True))
        self.assertEqual((a.subir, a.remoto, a.carpeta_drive, a.simular, a.sin_uso, a.ocultas),
                         (True, "gd", "Z", True, "1a", True))
        w = cli.construir_parser().parse_args(["watch", "--limit", "90", "--notify", "--install", "--every", "3",
                                               "--compress", "--to", "d"])
        self.assertEqual((w.tope, w.notificar, w.instalar, w.cada, w.comprimir, w.en),
                         (90.0, True, True, 3, True, "d"))


class AliasesEnEspanol(Base):
    def test_mapa_de_comandos_y_opciones(self):
        for viejo, nuevo in {"escanear": "scan", "limpiar": "clean", "grandes": "big", "medios": "media",
                             "comprimir": "compress", "subir": "upload", "restaurar": "restore",
                             "archivados": "archived", "organizar": "organize", "deshacer": "undo",
                             "duplicados": "duplicates", "vigilar": "watch", "ia": "ai", "todo": "wizard",
                             "dependencias": "deps", "historial": "history", "paquetes": "packages",
                             "explorar": "explore"}.items():
            self.assertEqual(cli.traducir_argv([viejo]), [nuevo])
        self.assertEqual(cli.traducir_argv(["limpiar", "--simular", "--sin-uso", "30d", "-n", "3"]),
                         ["clean", "--dry-run", "--unused-for", "30d", "-n", "3"])

    def test_opcion_igual_valor(self):
        self.assertEqual(cli.traducir_argv(["escanear", ".", "--grande=5M", "--idioma=en"]),
                         ["scan", ".", "--big=5M", "--language=en"])

    def test_no_toca_valores_ni_rutas(self):
        # el valor de --config no es el comando; lo que viene después de -- se deja como está
        self.assertEqual(cli.traducir_argv(["--config", "ia", "escanear", "ia", "--", "--simular"]),
                         ["--config", "ia", "scan", "ia", "--", "--simular"])
        self.assertEqual(cli.traducir_argv(["history"]), ["history"])

    def test_valores_viejos_de_por_y_proveedor(self):
        p = cli.construir_parser()
        self.assertEqual(p.parse_args(cli.traducir_argv(["organizar", "x", "--por", "nombres"])).por, "names")
        self.assertEqual(p.parse_args(cli.traducir_argv(["organizar", "x", "--por=tipo"])).por, "type")
        self.assertEqual(p.parse_args(cli.traducir_argv(["organizar", "x", "--por", "ia"])).por, "ai")
        self.assertEqual(p.parse_args(cli.traducir_argv(["ia", "x", "--proveedor", "comando"])).proveedor, "command")

    def test_mismo_resultado_con_nombres_viejos(self):
        viejo = cli.construir_parser().parse_args(cli.traducir_argv(
            ["comprimir", "x", "--formato", "zip", "--borrar-original", "--subir", "--remoto=gd", "--simular",
             "--sin-uso", "1a", "--con-dependencias", "--carpeta-drive", "Z", "--destino", "d"]))
        nuevo = cli.construir_parser().parse_args(
            ["compress", "x", "--format", "zip", "--delete-original", "--upload", "--remote=gd", "--dry-run",
             "--unused-for", "1a", "--with-deps", "--drive-folder", "Z", "--dest", "d"])
        self.assertEqual({k: v for k, v in vars(viejo).items() if k != "func"},
                         {k: v for k, v in vars(nuevo).items() if k != "func"})

    def test_historial_igual_que_history(self):
        with mock.patch.object(config, "leer_registro", return_value=FILAS):
            nuevo = self.correr("history", "--search", "papelera")
            viejo = self.correr("historial", "--buscar", "papelera")
        self.assertEqual(nuevo, viejo)
        self.assertIn("/tmp/x", viejo[1])

    def test_explorar_simular_igual_que_explore_dry_run(self):
        with mock.patch.object(cli.explorar, "explorar", return_value=0) as ex:
            self.correr("explorar", self.tmp, "--definitivo", "--simular")
            self.correr("explore", self.tmp, "--permanent", "--dry-run")
        (a, b) = ex.call_args_list
        self.assertEqual(a.args[0], b.args[0])
        self.assertEqual((a.args[1].simular, a.kwargs), (b.args[1].simular, b.kwargs))
        self.assertTrue(a.args[1].simular)

    def test_vigilar_con_nombres_viejos(self):
        with mock.patch.object(vigilar, "revisar", return_value=False) as rev:
            codigo, _ = self.correr("vigilar", "--tope", "70", "--notificar", self.tmp)
        self.assertEqual(codigo, 0)
        self.assertEqual(rev.call_args.args[:3], ([self.tmp], 70.0, True))


class AyudaSoloEnIngles(Base):
    def ayuda(self, *argv):
        with _entorno(), contextlib.redirect_stdout(io.StringIO()) as salida, self.assertRaises(SystemExit):
            cli.main([*argv, "--help"])
        return salida.getvalue()

    def test_ninguna_ayuda_muestra_nombres_en_espanol(self):
        comandos = sorted(cli.construir_parser()._subparsers._group_actions[0].choices)
        self.assertIn("scan", comandos)
        textos = {"": self.ayuda()}
        for c in comandos:
            textos[c] = self.ayuda(c)
        viejos_cmd = re.compile(r"\b(" + "|".join(COMANDOS_VIEJOS) + r")\b")
        viejas_opc = re.compile("(?<![\\w-])(" + "|".join(re.escape(o) for o in OPCIONES_VIEJAS) + r")(?![\w-])")
        for c, texto in textos.items():
            self.assertEqual(viejos_cmd.findall(texto), [], (c, texto))
            self.assertEqual(viejas_opc.findall(texto), [], (c, texto))
        self.assertIn("scan", textos[""])
        self.assertIn("--dry-run", textos["clean"])
        self.assertIn("--unused-for", textos["scan"])
        self.assertIn("--language", textos[""])


class IdiomaPorDefecto(Base):
    def test_detectar_es_ingles_salvo_que_se_pida_espanol(self):
        with _entorno(), mock.patch("locale.getlocale", return_value=("es_AR", "UTF-8")):
            self.assertEqual(idiomas.detectar(None), "en")
            self.assertEqual(idiomas.detectar("auto"), "en")
            self.assertEqual(idiomas.detectar("en"), "en")
            self.assertEqual(idiomas.detectar("es"), "es")
        with _entorno(LANG="es_AR.UTF-8", LC_ALL="es_ES.UTF-8"):  # el locale del sistema ya no cuenta
            self.assertEqual(idiomas.detectar(None), "en")
            self.assertEqual(idiomas.detectar("auto"), "en")
        with _entorno(ZIPEADITO_IDIOMA="es", LANG="en_US.UTF-8"):
            self.assertEqual(idiomas.detectar(None), "es")
        with _entorno(ZIPEADITO_IDIOMA="en"):
            self.assertEqual(idiomas.detectar("es"), "en")

    def test_cli_sin_nada_configurado_habla_ingles(self):
        with mock.patch.object(config, "leer_registro", return_value=[]):
            codigo, salida = self.correr("history", idioma=None)
        self.assertEqual(codigo, 0)
        self.assertIn("Nothing logged yet in", salida)

    def test_locale_espanol_del_sistema_no_cambia_el_idioma(self):
        with mock.patch.object(config, "leer_registro", return_value=[]), \
                mock.patch("locale.getlocale", return_value=("es_AR", "UTF-8")):
            with _entorno(LANG="es_AR.UTF-8"), contextlib.redirect_stdout(io.StringIO()) as s:
                cli.main(["--config", self.cfg, "history"])
        self.assertIn("Nothing logged yet in", s.getvalue())

    def test_config_idioma_es_da_espanol(self):
        with open(self.cfg, "w", encoding="utf-8") as f:
            f.write('idioma = "es"\n')
        with mock.patch.object(config, "leer_registro", return_value=[]):
            codigo, salida = self.correr("history", idioma=None)
        self.assertEqual(codigo, 0)
        self.assertIn("Todavía no hay nada anotado en", salida)

    def test_language_es_da_espanol(self):
        with mock.patch.object(config, "leer_registro", return_value=[]):
            _, salida = self.correr("--language", "es", "history", idioma=None)
            _, viejo = self.correr("--idioma", "es", "historial", idioma=None)
        self.assertIn("Todavía no hay nada anotado en", salida)
        self.assertEqual(salida, viejo)

    def test_language_en_manda_sobre_la_config(self):
        with open(self.cfg, "w", encoding="utf-8") as f:
            f.write('idioma = "es"\n')
        with mock.patch.object(config, "leer_registro", return_value=[]):
            _, salida = self.correr("--language", "en", "history", idioma=None)
        self.assertIn("Nothing logged yet in", salida)

    def test_variable_de_entorno_pide_espanol(self):
        with mock.patch.object(config, "leer_registro", return_value=[]):
            _, salida = self.correr("history", idioma="es")
        self.assertIn("Todavía no hay nada anotado en", salida)


class AvisoDeDiscoInstalado(unittest.TestCase):
    def plan(self, so, empaquetado):
        banderas = {b: b == so for b in ("ES_WINDOWS", "ES_MAC", "ES_LINUX")}
        with mock.patch.multiple(plataforma, EMPAQUETADO=empaquetado, **banderas), \
                mock.patch.object(plataforma, "carpeta_estado", return_value="/estado"), \
                mock.patch.object(vigilar.sys, "executable", "/apps/Zipeadito"), \
                mock.patch.object(vigilar.os, "getuid", return_value=501, create=True):
            return vigilar.plan_instalacion(80, ["/"], 6)

    def test_el_lanzador_escrito_usa_el_comando_en_ingles(self):
        for so in ("ES_LINUX", "ES_MAC", "ES_WINDOWS"):
            archivos, _ = self.plan(so, False)
            lanzador = next(t for r, t in archivos.items() if r.endswith((".py", ".pyw")))
            self.assertIn("main(['watch', '--notify', '--limit', '80'", lanzador, so)
            self.assertNotIn("vigilar'", lanzador, so)
            self.assertNotIn("--notificar", lanzador, so)
            self.assertNotIn("--tope", lanzador, so)
            argv = ast.literal_eval(re.search(r"main\((\[.*\])\)", lanzador).group(1))
            args = cli.construir_parser().parse_args(argv)
            self.assertEqual((args.comando, args.notificar, args.tope), ("watch", True, 80.0), so)

    def test_la_app_empaquetada_se_llama_con_watch(self):
        for so in ("ES_LINUX", "ES_MAC", "ES_WINDOWS"):
            archivos, comandos = self.plan(so, True)
            texto = " ".join(archivos.values()) + " ".join(" ".join(c) for c in comandos)
            self.assertIn("/apps/Zipeadito", texto, so)
            if so != "ES_MAC":
                self.assertIn("watch --notify --limit 80", texto.replace("</string><string>", " "), so)
            self.assertIn("watch", texto.replace("</string><string>", " "), so)
            self.assertNotIn("--notificar", texto, so)

    def test_instalar_escribe_el_comando_nuevo_en_el_lanzador(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        with mock.patch.multiple(plataforma, EMPAQUETADO=False, ES_WINDOWS=False, ES_MAC=False, ES_LINUX=True), \
                mock.patch.object(plataforma, "carpeta_estado", return_value=tmp), \
                mock.patch.object(vigilar.subprocess, "run") as run, \
                contextlib.redirect_stdout(io.StringIO()):
            run.return_value.returncode = 0
            self.assertTrue(vigilar.instalar(80, ["/"], 6, lambda *_: True))
        with open(os.path.join(tmp, "vigilar.py"), encoding="utf-8") as f:
            self.assertIn("main(['watch', '--notify', '--limit', '80'", f.read())


class VentanaUsaNombresEnIngles(unittest.TestCase):
    def test_app_no_llama_a_la_cli_con_nombres_en_espanol(self):
        with open(APP_GUI, encoding="utf-8") as f:
            arbol = ast.parse(f.read())
        viejos = set(OPCIONES_VIEJAS)
        for nodo in ast.walk(arbol):
            if isinstance(nodo, ast.List) and nodo.elts and isinstance(nodo.elts[0], ast.Constant) \
                    and nodo.elts[0].value in cli.COMANDOS_ES:
                self.fail(f"app.py:{nodo.lineno}: comando en español {nodo.elts[0].value!r}")
            if isinstance(nodo, ast.Constant) and isinstance(nodo.value, str) and nodo.value in viejos:
                self.fail(f"app.py:{nodo.lineno}: opción en español {nodo.value!r}")



class HistorialEnIngles(unittest.TestCase):
    def test_destino_definitivo_sale_en_ingles(self):
        import tempfile, shutil
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        log = os.path.join(tmp, "r.log")
        with open(log, "w", encoding="utf-8") as f:
            f.write("2026-12-20 10:00:00\tborrado\t/x/node_modules\t2048\tdefinitivo\n")
        salida = io.StringIO()
        with mock.patch.object(config, "RUTA_REGISTRO", log), contextlib.redirect_stdout(salida):
            self.assertEqual(cli.main(["--language", "en", "history"]), 0)
        self.assertIn("deleted permanently", salida.getvalue())
        self.assertNotIn("definitivo", salida.getvalue())


if __name__ == "__main__":
    unittest.main()
