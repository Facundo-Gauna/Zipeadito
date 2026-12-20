"""Subir y bajar de Drive con un rclone de mentira, y los conectores de IA sin red ni claves reales."""
import contextlib
import http.server
import io
import json
import os
import shutil
import stat
import sys
import tempfile
import threading
import types
import unittest
from unittest import mock

try:
    from tests import _rutas  # noqa: F401
except ImportError:
    import _rutas  # noqa: F401

from zipeadito import drive
import zipeadito_ia as conectores

FALSOS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "falsos")


def _callado(f, *a, **k):
    with contextlib.redirect_stdout(io.StringIO()) as salida:
        return f(*a, **k), salida.getvalue()


class DriveConRcloneFalso(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.nube = os.path.join(self.tmp, "nube")
        os.makedirs(self.nube)
        bin_ = os.path.join(self.tmp, "bin")
        os.makedirs(bin_)
        script = os.path.join(FALSOS, "rclone.py")
        if os.name == "nt":
            with open(os.path.join(bin_, "rclone.bat"), "w") as f:
                f.write(f'@"{sys.executable}" "{script}" %*\n')
        else:
            ruta = os.path.join(bin_, "rclone")
            with open(ruta, "w") as f:
                f.write(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n')
            os.chmod(ruta, os.stat(ruta).st_mode | stat.S_IEXEC)
        entorno = {"PATH": bin_ + os.pathsep + os.environ.get("PATH", ""), "RCLONE_FALSO_RAIZ": self.nube}
        p = mock.patch.dict(os.environ, entorno)
        p.start()
        self.addCleanup(p.stop)
        r = mock.patch.object(drive, "registrar", lambda *a: None)
        r.start()
        self.addCleanup(r.stop)
        self.archivo = os.path.join(self.tmp, "TP1 [final].tar.zst")
        with open(self.archivo, "wb") as f:
            f.write(os.urandom(5000))

    def test_sube_verifica_y_baja(self):
        d = drive.Drive("falso:", "Zipeadito")
        remoto, _ = _callado(d.subir, self.archivo, "facultad")
        self.assertEqual(remoto, "falso:Zipeadito/facultad/TP1 [final].tar.zst")
        en_nube = os.path.join(self.nube, "Zipeadito", "facultad", "TP1 [final].tar.zst")
        with open(en_nube, "rb") as a, open(self.archivo, "rb") as b:
            self.assertEqual(a.read(), b.read())
        bajada = os.path.join(self.tmp, "bajada")
        local, _ = _callado(drive.bajar, remoto, bajada)
        with open(local, "rb") as a, open(self.archivo, "rb") as b:
            self.assertEqual(a.read(), b.read())
        with self.assertRaises(FileExistsError):
            drive.bajar(remoto, bajada)   # nunca pisa lo que ya está

    def test_si_la_copia_llega_distinta_avisa(self):
        d = drive.Drive("falso", "Zipeadito")
        with mock.patch.dict(os.environ, {"RCLONE_FALSO_FALLA": "corromper"}):
            remoto, salida = _callado(d.subir, self.archivo)
        self.assertIsNone(remoto)
        self.assertIn("no coincide", salida)

    def test_si_falla_la_subida_devuelve_none(self):
        d = drive.Drive("falso", "Zipeadito")
        with mock.patch.dict(os.environ, {"RCLONE_FALSO_FALLA": "copiar"}):
            remoto, salida = _callado(d.subir, self.archivo)
        self.assertIsNone(remoto)
        self.assertIn("falló la subida", salida)

    def test_bajada_corrupta_se_borra(self):
        os.makedirs(os.path.join(self.nube, "Z"))
        shutil.copy(self.archivo, os.path.join(self.nube, "Z", "a.zip"))
        bajada = os.path.join(self.tmp, "b")
        with mock.patch.dict(os.environ, {"RCLONE_FALSO_FALLA": "corromper"}):
            with self.assertRaises(RuntimeError):
                _callado(drive.bajar, "falso:Z/a.zip", bajada)
        self.assertFalse(os.path.exists(os.path.join(bajada, "a.zip")))

    def test_remoto_que_no_existe(self):
        with self.assertRaises(RuntimeError) as e:
            drive.Drive("gdrive")
        self.assertIn("falso", str(e.exception))

    def test_espacio(self):
        self.assertIn("Free", drive.Drive("falso").espacio())

    def test_sin_rclone(self):
        with mock.patch.object(drive, "hay", return_value=None):
            with self.assertRaises(RuntimeError) as e:
                drive.Drive("falso")
        self.assertIn("rclone", str(e.exception))


RESPUESTA = {"items": [{"ruta": "TP1", "categoria": "facultad", "accion": "comprimir"}],
             "grupos": [{"nombre": "TP", "rutas": ["TP1"], "motivo": "nombres parecidos"}]}


class ConectoresDeIA(unittest.TestCase):
    def test_lee_json_aunque_venga_con_texto_o_bloque_de_codigo(self):
        self.assertEqual(conectores._json_de("```json\n" + json.dumps(RESPUESTA) + "\n```"), RESPUESTA)
        self.assertEqual(conectores._json_de("Acá va: " + json.dumps(RESPUESTA) + " listo"), RESPUESTA)

    def test_programa_propio_recibe_json_y_responde(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        prog = os.path.join(tmp, "ia.py")
        with open(prog, "w") as f:
            f.write("import json, sys\nd = json.load(sys.stdin)\n"
                    "print(json.dumps({'items': [{'ruta': i['ruta']} for i in d['items']], 'grupos': []}))\n")
        cfg = {"proveedor": "comando", "comando": f'"{sys.executable}" "{prog}"'}
        datos = [{"ruta": f"p{i}"} for i in range(250)]
        r = conectores.clasificar(datos, cfg)
        self.assertEqual([i["ruta"] for i in r["items"]], [d["ruta"] for d in datos])  # en lotes de 100
        self.assertTrue(conectores.probar(cfg)[0])

    def test_programa_propio_que_falla(self):
        cfg = {"proveedor": "comando", "comando": f'"{sys.executable}" -c "import sys; sys.exit(2)"'}
        with self.assertRaises(RuntimeError):
            conectores.clasificar([{"ruta": "a"}], cfg)
        self.assertFalse(conectores.probar({"proveedor": "comando", "comando": "no-existe-xyz"})[0])
        self.assertFalse(conectores.probar({"proveedor": "comando", "comando": ""})[0])

    def test_ollama_local(self):
        pedidos = []

        class Manejador(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _responder(self, datos):
                cuerpo = json.dumps(datos).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(cuerpo)))
                self.end_headers()
                self.wfile.write(cuerpo)

            def do_GET(self):
                self._responder({"models": [{"name": "llama3.2:latest"}]})

            def do_POST(self):
                pedidos.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                self._responder({"message": {"content": json.dumps(RESPUESTA)}})

        servidor = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Manejador)
        threading.Thread(target=servidor.serve_forever, daemon=True).start()
        self.addCleanup(servidor.server_close)
        self.addCleanup(servidor.shutdown)
        url = f"http://127.0.0.1:{servidor.server_address[1]}"
        cfg = {"proveedor": "ollama", "url_ollama": url}
        self.assertEqual(conectores.clasificar([{"ruta": "TP1"}], cfg), RESPUESTA)
        self.assertEqual(pedidos[0]["model"], "llama3.2")
        self.assertEqual(pedidos[0]["format"], "json")
        self.assertTrue(conectores.probar(cfg)[0])
        ok, texto = conectores.probar({**cfg, "modelo": "mistral"})
        self.assertFalse(ok)
        self.assertIn("ollama pull mistral", texto)

    def _sdk_falso(self, stop_reason="end_turn"):
        llamadas = []

        class Error(Exception):
            pass

        def crear(**kw):
            llamadas.append(kw)
            return types.SimpleNamespace(stop_reason=stop_reason, content=[
                types.SimpleNamespace(type="text", text=json.dumps(RESPUESTA))])

        cliente = types.SimpleNamespace(
            beta=types.SimpleNamespace(messages=types.SimpleNamespace(create=crear)),
            models=types.SimpleNamespace(retrieve=lambda m: types.SimpleNamespace(id=m, display_name="Modelo")))
        sdk = types.SimpleNamespace(Anthropic=lambda **kw: (llamadas.append({"cliente": kw}), cliente)[1],
                                    AuthenticationError=Error, NotFoundError=Error)
        return sdk, llamadas

    def test_anthropic_con_sdk_falso(self):
        sdk, llamadas = self._sdk_falso()
        with mock.patch.dict(sys.modules, {"anthropic": sdk}), \
                mock.patch.object(conectores.claves, "leer", return_value="clave-de-prueba"):
            r = conectores.clasificar([{"ruta": "TP1"}], {"proveedor": "anthropic"})
            ok, _ = conectores.probar({"proveedor": "anthropic"})
        self.assertEqual(r, RESPUESTA)
        self.assertTrue(ok)
        self.assertEqual(llamadas[0], {"cliente": {"api_key": "clave-de-prueba"}})
        self.assertEqual(llamadas[1]["system"], conectores.INSTRUCCIONES)
        self.assertEqual(json.loads(llamadas[1]["messages"][0]["content"]), [{"ruta": "TP1"}])

    def test_anthropic_que_se_niega(self):
        sdk, _ = self._sdk_falso(stop_reason="refusal")
        with mock.patch.dict(sys.modules, {"anthropic": sdk}), \
                mock.patch.object(conectores.claves, "leer", return_value=None):
            with self.assertRaises(RuntimeError):
                conectores.clasificar([{"ruta": "TP1"}], {"proveedor": "anthropic"})

    def test_sin_sdk_explica_como_instalarlo(self):
        with mock.patch.dict(sys.modules, {"anthropic": None}):
            with self.assertRaises(RuntimeError) as e:
                conectores.clasificar([{"ruta": "a"}], {"proveedor": "anthropic"})
        self.assertIn("deps --install", str(e.exception))

    def test_ia_apagada(self):
        with self.assertRaises(RuntimeError):
            conectores.clasificar([{"ruta": "a"}], {"proveedor": "ninguno"})
        self.assertFalse(conectores.probar({"proveedor": "ninguno"})[0])


if __name__ == "__main__":
    unittest.main()
