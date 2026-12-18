"""Un recorrido completo por la línea de comandos, como lo haría una persona: escanear, liberar,
comprimir borrando el original, restaurar, ordenar y deshacer. Todo en una carpeta temporal."""
import contextlib
import io
import os
import shutil
import tempfile
import time
import unittest
from unittest import mock

try:
    from tests import _rutas  # noqa: F401
except ImportError:
    import _rutas  # noqa: F401

from zipeadito import archivados, cli, config, organizar, vigilar

VIEJO = time.time() - 400 * 86400


def _escribir(ruta, texto="x" * 2000, viejo=True):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "w") as f:
        f.write(texto)
    if viejo:
        os.utime(ruta, (VIEJO, VIEJO))


def _responder(prompt=""):
    """Contesta como alguien que acepta todo: «t» donde se puede elegir todo, «s» en el resto."""
    return "t" if "[t]" in prompt.lower() else "s"


class LineaDeComandos(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        for objeto, nombre, valor in ((config, "RUTA_REGISTRO", "registro.log"),
                                      (archivados, "RUTA", "archivados.json"),
                                      (organizar, "CARPETA_MOVIMIENTOS", "movimientos")):
            p = mock.patch.object(objeto, nombre, os.path.join(self.tmp, "estado", valor))
            p.start()
            self.addCleanup(p.stop)
        self.cfg = os.path.join(self.tmp, "config.toml")
        self.raiz = os.path.join(self.tmp, "datos")
        r = self.raiz
        _escribir(os.path.join(r, "facultad", "TP1", "package.json"), '{"name": "tp1"}')
        _escribir(os.path.join(r, "facultad", "TP1", "package-lock.json"), "{}")
        _escribir(os.path.join(r, "facultad", "TP1", "src", "index.js"), "console.log('hola')\n" * 300)
        _escribir(os.path.join(r, "facultad", "TP1", "node_modules", "lib", "a.js"), "y" * 50000)
        _escribir(os.path.join(r, "facultad", "TP2", "requirements.txt"), "requests\n")
        _escribir(os.path.join(r, "facultad", "TP2", "main.py"), "print('tp2')\n" * 300)
        _escribir(os.path.join(r, "facultad", "TP2", ".venv", "lib", "b.py"), "z" * 50000)
        _escribir(os.path.join(r, "facultad", "TP2", ".venv", "pyvenv.cfg"), "home = /usr/bin\n")
        _escribir(os.path.join(r, "activo", "package.json"), '{"name": "activo"}', viejo=False)
        _escribir(os.path.join(r, "activo", "package-lock.json"), "{}", viejo=False)
        _escribir(os.path.join(r, "activo", "node_modules", "c.js"), "w" * 50000, viejo=False)

    def correr(self, *argv, respuestas=_responder):
        with mock.patch("builtins.input", side_effect=respuestas), \
                contextlib.redirect_stdout(io.StringIO()) as salida:
            codigo = cli.main(["--config", self.cfg, *argv])
        return codigo, salida.getvalue()

    def existe(self, *partes):
        return os.path.exists(os.path.join(self.raiz, *partes))

    def test_recorrido_completo(self):
        codigo, salida = self.correr("escanear", self.raiz)
        self.assertEqual(codigo, 0)
        for nombre in ("TP1", "TP2", "activo"):
            self.assertIn(nombre, salida)

        # Liberar en modo prueba no toca nada
        self.correr("limpiar", self.raiz, "--sin-uso", "30d", "--simular")
        self.assertTrue(self.existe("facultad", "TP1", "node_modules"))

        # Liberar de verdad: solo lo que no se usa hace más de 30 días
        codigo, _ = self.correr("limpiar", self.raiz, "--sin-uso", "30d")
        self.assertEqual(codigo, 0)
        self.assertFalse(self.existe("facultad", "TP1", "node_modules"))
        self.assertFalse(self.existe("facultad", "TP2", ".venv"))
        self.assertTrue(self.existe("activo", "node_modules"))

        # Comprimir lo viejo y borrar el original (solo después de verificar)
        destino = os.path.join(self.tmp, "comprimidos")
        codigo, salida = self.correr("comprimir", self.raiz, "--sin-uso", "30d", "--formato", "zip",
                                     "--destino", destino, "--borrar-original")
        self.assertEqual(codigo, 0, salida)
        self.assertEqual(salida.count("listo y verificado"), 2)
        self.assertFalse(self.existe("facultad", "TP1"))
        self.assertFalse(self.existe("facultad", "TP2"))
        self.assertTrue(self.existe("activo"))
        self.assertEqual(sorted(i["nombre"] for i in archivados.cargar()), ["TP1.zip", "TP2.zip"])

        _, salida = self.correr("archivados")
        self.assertIn("(borrada)", salida)

        # Restaurar vuelve a dejar todo igual
        codigo, _ = self.correr("restaurar", "TP1", respuestas=["s", "n"])
        self.assertEqual(codigo, 0)
        with open(os.path.join(self.raiz, "facultad", "TP1", "src", "index.js")) as f:
            self.assertEqual(f.read(), "console.log('hola')\n" * 300)

        # Ordenar por nombre y deshacer
        for n in ("TP-a", "TP-b", "tp_final"):
            _escribir(os.path.join(self.raiz, "sueltos", n, "notas.txt"))
        codigo, salida = self.correr("organizar", os.path.join(self.raiz, "sueltos"), "--por", "nombres")
        self.assertEqual(codigo, 0, salida)
        self.assertTrue(self.existe("sueltos", "TP", "TP-a"))
        codigo, _ = self.correr("deshacer")
        self.assertEqual(codigo, 0)
        self.assertTrue(self.existe("sueltos", "TP-a"))
        self.assertFalse(self.existe("sueltos", "TP"))

    def test_responder_que_no_no_borra_nada(self):
        self.correr("limpiar", self.raiz, "--sin-uso", "30d", respuestas=lambda p="": "n")
        self.assertTrue(self.existe("facultad", "TP1", "node_modules"))
        destino = os.path.join(self.tmp, "c")
        self.correr("comprimir", self.raiz, "--sin-uso", "30d", "--formato", "zip", "--destino", destino,
                    "--borrar-original", respuestas=lambda p="": "n")
        self.assertTrue(self.existe("facultad", "TP1", "src"))
        self.assertFalse(os.path.isdir(destino) and os.listdir(destino))

    def test_carpeta_que_no_existe(self):
        codigo, salida = self.correr("escanear", os.path.join(self.tmp, "nada"))
        self.assertEqual(codigo, 2)
        self.assertIn("No existe", salida)


class ComprimirAlPasarElTope(LineaDeComandos):
    """`vigilar --comprimir`: solo ofrece comprimir si pasaste el tope, y nunca sin preguntar."""
    test_recorrido_completo = test_responder_que_no_no_borra_nada = test_carpeta_que_no_existe = None

    def disco(self, pct):
        p = mock.patch.object(vigilar, "uso", return_value=(int(pct), 100, float(pct)))
        p.start()
        self.addCleanup(p.stop)

    def comprimidos(self):
        return [os.path.join(d, f) for d, _, fs in os.walk(self.raiz) for f in fs
                if f.endswith((".tar.zst", ".7z", ".zip", ".tar.xz", ".tar"))]

    def vigilar(self, *extra, respuestas=_responder):
        return self.correr("vigilar", "--tope", "80", "--comprimir", "--en", self.raiz, "--sin-uso", "30d",
                           *extra, self.raiz, respuestas=respuestas)

    def test_debajo_del_tope_no_pregunta_ni_comprime(self):
        self.disco(50)
        preguntas = []
        codigo, salida = self.vigilar(respuestas=lambda p="": preguntas.append(p) or "s")
        self.assertEqual(codigo, 0)
        self.assertIn("debajo del tope", salida)
        self.assertEqual(preguntas, [])
        self.assertEqual(self.comprimidos(), [])

    def test_pasado_y_decir_que_no_no_toca_nada(self):
        self.disco(90)
        codigo, salida = self.vigilar(respuestas=lambda p="": "n")
        self.assertEqual(codigo, 0)
        self.assertIn("No comprimí nada", salida)
        self.assertEqual(self.comprimidos(), [])

    def test_pasado_pregunta_por_cada_proyecto(self):
        self.disco(90)
        preguntas = []

        def responder(p=""):
            preguntas.append(p)
            if "Te muestro" in p:
                return "s"
            return "s" if "TP1" in salida_hasta_ahora() else "n"
        buffer = io.StringIO()
        salida_hasta_ahora = buffer.getvalue
        with mock.patch("builtins.input", side_effect=responder), contextlib.redirect_stdout(buffer):
            codigo = cli.main(["--config", self.cfg, "vigilar", "--tope", "80", "--comprimir", "--en", self.raiz,
                               "--sin-uso", "30d", self.raiz])
        self.assertEqual(codigo, 0)
        self.assertTrue(any("Te muestro" in p for p in preguntas))
        self.assertGreaterEqual(sum("¿Comprimir?" in p for p in preguntas), 2)  # una por proyecto viejo
        # el proyecto con cambios recientes ni se ofrece
        self.assertNotIn(os.path.join("activo"), [os.path.relpath(os.path.dirname(c), self.raiz)
                                                   for c in self.comprimidos()])
        self.assertTrue(self.comprimidos())

    def test_modo_prueba_no_comprime(self):
        self.disco(90)
        codigo, _ = self.vigilar("--simular")
        self.assertEqual(codigo, 0)
        self.assertEqual(self.comprimidos(), [])

    def test_sin_comprimir_solo_avisa(self):
        self.disco(90)
        with mock.patch("builtins.input", side_effect=AssertionError("no debería preguntar")), \
                contextlib.redirect_stdout(io.StringIO()) as salida:
            codigo = cli.main(["--config", self.cfg, "vigilar", "--tope", "80", self.raiz])
        self.assertEqual(codigo, 0)
        self.assertIn("zipeadito vigilar --comprimir", salida.getvalue())
        self.assertEqual(self.comprimidos(), [])

    def test_la_notificacion_menciona_comprimir(self):
        self.disco(90)
        with mock.patch.object(vigilar.plataforma, "notificar") as notificar, \
                contextlib.redirect_stdout(io.StringIO()):
            vigilar.revisar([self.raiz], 80, True, True)
        self.assertIn("comprimir", notificar.call_args[0][1])

    def test_configuracion_por_defecto(self):
        vcfg = config.cargar(self.cfg)["vigilar"]
        self.assertTrue(vcfg["ofrecer_comprimir"])
        self.assertEqual(vcfg["buscar_en"], "~")


if __name__ == "__main__":
    unittest.main()
