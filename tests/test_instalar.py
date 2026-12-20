"""Pruebas de los comandos de pipx que arma instalar.py (sin correr pipx de verdad)."""
import os
import sys
import unittest
from unittest import mock

try:
    from tests import _rutas
except ImportError:
    import _rutas
del _rutas
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import instalar

PIPX = ["/usr/bin/pipx"]
NUCLEO, GUI, IA = "/r/paquetes/zipeadito", "/r/paquetes/zipeadito-gui", "/r/paquetes/zipeadito-ia"


class ComandosPipx(unittest.TestCase):
    def test_solo_el_nucleo(self):
        cmds = instalar.comandos_pipx(PIPX, "/usr/bin/python", NUCLEO, [], [], False)
        self.assertEqual(cmds, [PIPX + ["install", "--python", "/usr/bin/python",
                                        "--system-site-packages", NUCLEO]])

    def test_ventana_y_ia_sin_deps_para_que_uv_no_busque_zipeadito_en_pypi(self):
        cmds = instalar.comandos_pipx(PIPX, "/usr/bin/python", NUCLEO, [GUI], [IA], False)
        self.assertEqual(cmds[1], PIPX + ["inject", "--include-apps", "--pip-args=--no-deps", "zipeadito", GUI])
        self.assertEqual(cmds[2], PIPX + ["inject", "--pip-args=--no-deps", "zipeadito", IA])

    def test_nunca_usa_force_con_python(self):
        for ya in (False, True):
            for cmd in instalar.comandos_pipx(PIPX, "/usr/bin/python", NUCLEO, [GUI], [IA], ya):
                self.assertFalse("--force" in cmd and "--python" in cmd, cmd)

    def test_si_ya_estaba_instalado_lo_reemplaza_sin_desinstalar(self):
        # Si la instalación nueva falla, la anterior sigue andando: nunca se desinstala primero.
        cmds = instalar.comandos_pipx(PIPX, "/usr/bin/python", NUCLEO, [GUI], [], True)
        self.assertNotIn(PIPX + ["uninstall", "zipeadito"], cmds)
        self.assertEqual(cmds[0], PIPX + ["install", "--force", "--system-site-packages", NUCLEO])
        self.assertEqual(cmds[1][len(PIPX)], "inject")
        self.assertIn("--force", cmds[1])

    def test_detecta_si_ya_esta_instalado(self):
        for salida, esperado in (("zipeadito 0.7.0\notro 1.0\n", True), ("zipeadito-x 1\n", False), ("", False)):
            with mock.patch.object(instalar.subprocess, "run",
                                   return_value=mock.Mock(stdout=salida, returncode=0)):
                self.assertEqual(instalar.instalado_en_pipx(PIPX), esperado)

    def test_instala_en_orden_y_corta_si_falla(self):
        corridos = []

        def correr(cmd):
            corridos.append(cmd)
            return len(corridos) < 2     # el segundo (la ventana) falla
        with mock.patch.object(instalar, "instalado_en_pipx", return_value=False), \
             mock.patch.object(instalar, "correr", side_effect=correr), \
             mock.patch.object(instalar, "anotar_paquetes") as anota, \
             mock.patch.object(instalar.subprocess, "run"):
            ok = instalar.instalar_con_pipx(PIPX, NUCLEO, [GUI], [IA])
        self.assertFalse(ok)
        self.assertEqual(len(corridos), 2)
        anota.assert_called_once()


if __name__ == "__main__":
    unittest.main()
