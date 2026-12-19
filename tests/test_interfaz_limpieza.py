"""Pestañas Explorar disco, Paquetes e Historial de la página Liberar (solo si hay pantalla)."""
import gc
import os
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
from zipeadito import config, pacman, util

try:
    from tests.test_interfaz import _hay_pantalla
except ImportError:
    from test_interfaz import _hay_pantalla


def _pestanas(app):
    return [app.notebook.tab(i, "text") for i in range(app.notebook.index("end"))]


@unittest.skipUnless(_hay_pantalla(), "sin Tkinter o sin pantalla")
class Limpieza(unittest.TestCase):
    def setUp(self):
        from zipeadito import vigilar
        self.base = tempfile.mkdtemp()
        parches = [mock.patch.object(vigilar, "uso", return_value=(10, 100, 10.0)),
                   mock.patch.dict(os.environ, {"XDG_DATA_HOME": os.path.join(self.base, "datos")}),
                   mock.patch.object(config, "RUTA_REGISTRO", os.path.join(self.base, "estado", "registro.log")),
                   mock.patch.object(pacman, "disponible", return_value=False)]
        for p in parches:
            p.start()
            self.addCleanup(p.stop)
        self.carpeta = os.path.join(self.base, "arriba")
        os.makedirs(os.path.join(self.carpeta, "sub"))
        with open(os.path.join(self.carpeta, "chico.txt"), "w") as f:
            f.write("x" * 10)
        with open(os.path.join(self.carpeta, "grande.bin"), "wb") as f:
            f.write(b"x" * 200000)
        with open(os.path.join(self.carpeta, "sub", "dentro.bin"), "wb") as f:
            f.write(b"x" * 50000)

    def _app(self):
        import tkinter as tk
        from zipeadito_gui import app as gui
        self.raiz = tk.Tk()
        self.addCleanup(self._cerrar)
        self.app = gui.App(self.raiz)
        self.preguntas = []
        self.app.dialogo_si_no = lambda t, d: (self.preguntas.append(t), self.si)[1]
        self.app.dialogo_largo = lambda t, texto, preg: (self.preguntas.append(texto + "\n" + preg), self.si)[1]
        self.app.avisar = lambda t, tipo="info": self.preguntas.append("AVISO: " + t)
        self.si = True
        return self.app

    def _cerrar(self):
        util.INTERFAZ = None
        self.raiz.destroy()
        self.app = self.raiz = None
        gc.collect()

    def esperar(self, cond, t=20):
        fin = time.time() + t
        while time.time() < fin:
            self.raiz.update()
            time.sleep(0.02)
            if cond():
                return True
        return False

    def libre(self):
        a = self.app
        return not a.hilo.is_alive() and not a.trabajando.cget("text") and a.cola.empty()

    def _nombres(self):
        return [self.app.exp_arbol.item(i, "text") for i in self.app.exp_arbol.get_children()]

    def test_tres_pestanas_y_paquetes_oculta_sin_pacman(self):
        app = self._app()
        self.assertEqual([t for t in _pestanas(app) if t in ("Explorar disco", "Paquetes", "Historial")],
                         ["Explorar disco", "Historial"])

    def test_paquetes_aparece_con_pacman(self):
        filas = [("firefox", 300 << 20, True, False), ("libx", 5 << 20, False, False), ("yay", 9 << 20, True, True)]
        with mock.patch.object(pacman, "disponible", return_value=True), \
                mock.patch.object(pacman, "listar", return_value=filas), \
                mock.patch.object(pacman, "pacnew", return_value=["/etc/x.pacnew"]):
            app = self._app()
            self.assertIn("Paquetes", _pestanas(app))
            app.paq_cargar()
            self.assertTrue(self.esperar(lambda: app.paq_arbol.get_children() and self.libre()))
            self.assertEqual([app.paq_arbol.item(i, "text") for i in app.paq_arbol.get_children()],
                             ["firefox", "libx", "yay"])
            app.paq_explicitos.set(True)
            app.paq_cargar()
            self.assertTrue(self.esperar(lambda: len(app.paq_arbol.get_children()) == 2 and self.libre()))
            self.assertIn("x.pacnew", app.paq_aviso.cget("text"))

    def test_explorar_lista_ordenado_entra_y_sube(self):
        app = self._app()
        app.exp_ir(self.carpeta)
        self.assertTrue(self.esperar(lambda: self._nombres() and self.libre()))
        self.assertEqual(self._nombres(), ["grande.bin", "sub/", "chico.txt"])
        sub = [i for i in app.exp_arbol.get_children() if app.exp_arbol.item(i, "text") == "sub/"][0]
        app.exp_arbol.selection_set(sub)
        app.exp_entrar()
        self.assertTrue(self.esperar(lambda: self._nombres() == ["dentro.bin"] and self.libre()))
        self.assertEqual(app.exp_actual, os.path.join(self.carpeta, "sub"))
        app.exp_subir()
        self.assertTrue(self.esperar(lambda: len(self._nombres()) == 3 and self.libre()))
        self.assertEqual(app.exp_actual, self.carpeta)

    def _elegir(self, nombre):
        app = self.app
        app.exp_ir(self.carpeta)
        self.assertTrue(self.esperar(lambda: self._nombres() and self.libre()))
        iid = [i for i in app.exp_arbol.get_children() if app.exp_arbol.item(i, "text") == nombre][0]
        app.exp_arbol.selection_set(iid)

    def test_modo_prueba_no_toca_nada(self):
        app = self._app()
        self._elegir("grande.bin")
        app.simular.set(True)
        app.exp_borrar(False)
        app.exp_borrar(True)
        self.raiz.update()
        self.assertTrue(os.path.exists(os.path.join(self.carpeta, "grande.bin")))
        self.assertEqual(len([p for p in self.preguntas if not p.startswith("AVISO: Modo prueba")]), 0)
        self.assertTrue(any("Modo prueba" in p for p in self.preguntas))
        self.assertFalse(os.path.exists(config.RUTA_REGISTRO))

    def test_a_la_papelera_dice_movido_y_registra(self):
        app = self._app()
        self._elegir("grande.bin")
        app.simular.set(False)
        app.exp_borrar(False)
        destino = os.path.join(self.carpeta, "grande.bin")
        self.assertTrue(self.esperar(lambda: not os.path.exists(destino) and self.libre()))
        self.assertTrue(os.path.exists(os.path.join(self.base, "datos", "Trash", "files", "grande.bin")))
        self.assertIn("Movido a la papelera", app.log.get("1.0", "end"))
        self.assertNotIn("Liberado", app.log.get("1.0", "end"))
        self.assertTrue(self.esperar(lambda: "grande.bin" not in self._nombres()))
        self.assertTrue(any("grande.bin" in f[2] for f in config.leer_registro()))

    def test_borrar_para_siempre_confirma_dos_veces_y_dice_liberado(self):
        app = self._app()
        self._elegir("chico.txt")
        app.simular.set(False)
        app.exp_borrar(True)
        destino = os.path.join(self.carpeta, "chico.txt")
        self.assertTrue(self.esperar(lambda: not os.path.exists(destino) and self.libre()))
        self.assertGreaterEqual(len(self.preguntas), 2)
        self.assertIn("Liberado", app.log.get("1.0", "end"))

    def test_si_dice_que_no_no_se_borra(self):
        app = self._app()
        self._elegir("chico.txt")
        app.simular.set(False)
        self.si = False
        app.exp_borrar(False)
        self.raiz.update()
        self.assertTrue(os.path.exists(os.path.join(self.carpeta, "chico.txt")))

    def _app_con_paquetes(self):
        p = [mock.patch.object(pacman, "disponible", return_value=True),
             mock.patch.object(pacman, "listar", return_value=[("foo", 1 << 20, True, False), ("bar", 2, False, False)]),
             mock.patch.object(pacman, "pacnew", return_value=[])]
        for x in p:
            x.start()
            self.addCleanup(x.stop)
        app = self._app()
        app.paq_cargar()
        self.assertTrue(self.esperar(lambda: app.paq_arbol.get_children() and self.libre()))
        app.paq_arbol.selection_set(app.paq_arbol.get_children()[0])
        return app

    def test_desinstalar_consulta_confirma_y_recien_entonces_desinstala(self):
        app = self._app_con_paquetes()
        app.simular.set(False)
        with mock.patch.object(pacman, "que_se_borraria", return_value=["foo 1.0", "dep 2.0"]) as q, \
                mock.patch.object(pacman, "desinstalar", return_value=True) as d:
            self.si = False
            app.paq_desinstalar()
            self.assertTrue(self.esperar(lambda: self.preguntas and self.libre()))
            self.raiz.update()
            q.assert_called_once_with(["foo"])
            d.assert_not_called()
            self.assertIn("dep 2.0", self.preguntas[-1])
            self.assertIn("2 paquetes", self.preguntas[-1])
            self.si = True
            app.paq_desinstalar()
            self.assertTrue(self.esperar(lambda: d.called and self.libre()))
            self.assertEqual(d.call_args[0][0], ["foo"])

    def test_desinstalar_con_lista_vacia_no_desinstala(self):
        app = self._app_con_paquetes()
        app.simular.set(False)
        with mock.patch.object(pacman, "desinstalar", return_value=True) as d:
            app._confirmar_desinstalar(["foo"], [])
            self.raiz.update()
            d.assert_not_called()
            self.assertTrue(any("no quitaría nada" in p for p in self.preguntas))

    def test_desinstalar_si_pacman_se_niega_muestra_el_error_y_no_ofrece(self):
        app = self._app_con_paquetes()
        app.simular.set(False)
        with mock.patch.object(pacman, "que_se_borraria", side_effect=OSError("lo necesita bar")), \
                mock.patch.object(pacman, "desinstalar") as d:
            app.paq_desinstalar()
            self.assertTrue(self.esperar(lambda: self.preguntas and self.libre()))
            d.assert_not_called()
            self.assertEqual(len(self.preguntas), 1)
            self.assertIn("lo necesita bar", self.preguntas[0])
            self.assertTrue(self.preguntas[0].startswith("AVISO"))

    def test_desinstalar_en_modo_prueba_solo_muestra(self):
        app = self._app_con_paquetes()
        app.simular.set(True)
        with mock.patch.object(pacman, "que_se_borraria", return_value=["foo 1.0"]), \
                mock.patch.object(pacman, "desinstalar") as d:
            app.paq_desinstalar()
            self.assertTrue(self.esperar(lambda: self.preguntas and self.libre()))
            d.assert_not_called()
            self.assertIn("Modo prueba", self.preguntas[-1])

    def test_historial_muestra_el_registro_mas_nuevo_arriba(self):
        os.makedirs(os.path.dirname(config.RUTA_REGISTRO))
        with open(config.RUTA_REGISTRO, "w") as f:
            f.write("2024-01-01 10:00\tpapelera\t/a/uno\t1024\t/t/uno\n"
                    "2024-01-02 10:00\tborrado\t/a/dos\t2048\t\n"
                    "2024-01-03 10:00\tcache\t/a/viejo\n")
        app = self._app()
        app.hist_actualizar()
        filas = [app.hist_arbol.item(i) for i in app.hist_arbol.get_children()]
        self.assertEqual([f["text"] for f in filas], ["2024-01-03 10:00", "2024-01-02 10:00", "2024-01-01 10:00"])
        self.assertEqual(list(filas[2]["values"][:2]), ["papelera", "/a/uno"])
        self.assertIn("2.0", filas[1]["values"][2])



class PreguntaDelicadaEnLaVentana(unittest.TestCase):
    """La ventana contesta sola la pregunta general (ya la hizo ella); la de zona delicada siempre llega a la persona."""

    def setUp(self):
        try:
            from zipeadito_gui import app as gui
        except ImportError:
            self.skipTest("sin Tkinter")
        self.gui = gui
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, self.tmp)
        self.rutas = []
        for nombre in ("delicada.bin", "normal.bin"):
            ruta = os.path.join(self.tmp, nombre)
            with open(ruta, "wb") as f:
                f.write(b"x" * 100)
            self.rutas.append(ruta)
        self.interfaz = mock.Mock()
        self.interfaz.si_no.return_value = False
        from zipeadito import borrar
        for p in (mock.patch.object(util, "INTERFAZ", self.interfaz),
                  mock.patch.object(config, "RUTA_REGISTRO", os.path.join(self.tmp, "r.log")),
                  mock.patch.dict(os.environ, {"XDG_DATA_HOME": os.path.join(self.tmp, "datos")}),
                  mock.patch.object(borrar, "delicada", lambda r: "es de un programa" if "delicada" in r else None)):
            p.start()
            self.addCleanup(p.stop)

    def test_la_delicada_pregunta_aunque_sea_la_primera_y_un_no_la_conserva(self):
        from zipeadito import explorar
        liberado, movido = explorar.borrar_seleccion(self.rutas, self.gui._YaConfirmado(), definitivo=False)
        self.interfaz.si_no.assert_called_once()
        self.assertIn("delicada.bin", self.interfaz.si_no.call_args[0][0])
        self.assertTrue(os.path.exists(self.rutas[0]))
        self.assertFalse(os.path.exists(self.rutas[1]))
        self.assertEqual(liberado, 0)
        self.assertGreater(movido, 0)

    def test_lista_vacia_no_gasta_la_respuesta_automatica(self):
        from zipeadito import explorar
        preg = self.gui._YaConfirmado()
        explorar.borrar_seleccion([], preg, definitivo=False)
        self.assertTrue(preg.si_no("¿general?"))
        self.interfaz.si_no.assert_not_called()


if __name__ == "__main__":
    unittest.main()
