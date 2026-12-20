"""Pruebas del revisor de dependencias y de que el núcleo funciona sin la IA."""
import os
import sys
import tempfile
import unittest
from unittest import mock


try:
    from tests import _rutas
except ImportError:
    import _rutas
del _rutas
from zipeadito import dependencias as dep, ia, plataforma


def _req(clave):
    return next(r for r in dep.requisitos() if r.clave == clave)


class Planes(unittest.TestCase):
    def _plan(self, so, gestor, claves, entorno=False, terminal=True, pipx=False, protegido=False):
        with mock.patch.object(plataforma, "NOMBRE_SO", so), \
             mock.patch.object(dep, "gestor", return_value=gestor), \
             mock.patch.object(dep, "en_entorno_propio", return_value=entorno), \
             mock.patch.object(dep, "en_pipx", return_value=pipx), \
             mock.patch.object(dep, "python_del_sistema_protegido", return_value=protegido), \
             mock.patch.object(dep, "hay", side_effect=lambda n: f"/usr/bin/{n}"), \
             mock.patch.object(dep.os, "geteuid", return_value=1000, create=True):
            reqs = [_req(c) for c in claves]
            return dep.plan(reqs, tiene_terminal=terminal)

    def test_arch_usa_pacman_con_sudo(self):
        pasos, no = self._plan("Linux", "pacman", ["7z", "rclone", "ffmpeg"])
        self.assertEqual(no, [])
        self.assertEqual(len(pasos), 1)
        self.assertEqual(pasos[0].comando[:4], ["sudo", "pacman", "-S", "--needed"])
        self.assertIn("7zip", pasos[0].comando)
        self.assertTrue(pasos[0].admin)

    def test_sin_terminal_usa_pkexec(self):
        pasos, _ = self._plan("Linux", "apt-get", ["7z"], terminal=False)
        self.assertEqual(pasos[0].comando[0], "pkexec")
        self.assertIn("p7zip-full", pasos[0].comando)

    def test_windows_usa_winget_y_avisa_las_condiciones(self):
        pasos, no = self._plan("Windows", "winget", ["7z", "rclone"])
        self.assertEqual(len(pasos), 2)
        self.assertIn("7zip.7zip", pasos[0].comando)
        self.assertIn("--accept-package-agreements", pasos[0].comando)
        self.assertIn("condiciones", pasos[0].aviso)
        self.assertFalse(pasos[0].admin)

    def test_mac_usa_brew_sin_contrasena(self):
        pasos, _ = self._plan("macOS", "brew", ["7z"])
        self.assertEqual(pasos[0].comando, ["brew", "install", "sevenzip"])

    def test_sin_gestor_explica_como_conseguirlo(self):
        pasos, no = self._plan("Windows", None, ["rclone"])
        self.assertEqual(pasos, [])
        self.assertTrue(no and no[0][1])

    def test_paquete_de_python_en_entorno_propio_va_por_pip(self):
        pasos, no = self._plan("Linux", "pacman", ["anthropic", "keyring"], entorno=True)
        self.assertEqual(no, [])
        self.assertEqual(pasos[0].comando[1:4], ["-m", "pip", "install"])
        self.assertIn("anthropic", pasos[0].comando)

    def test_en_pipx_inyecta(self):
        pasos, _ = self._plan("Linux", "pacman", ["anthropic"], entorno=True, pipx=True)
        self.assertEqual(pasos[0].comando[1:3], ["inject", "zipeadito"])

    def test_python_protegido_no_usa_pip(self):
        pasos, no = self._plan("Linux", None, ["anthropic"], protegido=True)
        self.assertEqual(pasos, [])
        self.assertIn("pipx", no[0][1])

    def test_componentes_salen_de_la_carpeta_de_paquetes(self):
        pasos, no = self._plan("Linux", "pacman", ["ia"], entorno=True)
        self.assertEqual(no, [])
        self.assertTrue(pasos[0].comando[-1].endswith(os.path.join("paquetes", "zipeadito-ia")))

    def test_la_ia_se_agrega_sin_include_apps(self):
        # pipx falla con --include-apps si el paquete no trae comandos, como zipeadito-ia.
        pasos, no = self._plan("Linux", "pacman", ["gui", "ia"], entorno=True, pipx=True)
        self.assertEqual(no, [])
        gui = next(p for p in pasos if p.comando[-1].endswith("zipeadito-gui"))
        ia = next(p for p in pasos if p.comando[-1].endswith("zipeadito-ia"))
        self.assertIn("--include-apps", gui.comando)
        self.assertNotIn("--include-apps", ia.comando)

    def test_componentes_con_pipx_van_sin_deps_y_con_force(self):
        # pipx 1.18 resuelve con uv: sin --no-deps no encuentra `zipeadito` (no está en PyPI).
        pasos, no = self._plan("Linux", "pacman", ["gui", "ia"], entorno=True, pipx=True)
        self.assertEqual(no, [])
        gui = next(p for p in pasos if p.comando[-1].endswith("zipeadito-gui"))
        ia = next(p for p in pasos if p.comando[-1].endswith("zipeadito-ia"))
        self.assertEqual(gui.comando[1:-2], ["inject", "--force", "--include-apps", "--pip-args=--no-deps"])
        self.assertEqual(ia.comando[1:-2], ["inject", "--force", "--pip-args=--no-deps"])
        self.assertEqual(gui.comando[-2], "zipeadito")

    def test_paquetes_de_pypi_con_pipx_siguen_con_sus_dependencias(self):
        pasos, _ = self._plan("Linux", "pacman", ["anthropic"], entorno=True, pipx=True)
        self.assertNotIn("--pip-args=--no-deps", pasos[0].comando)
        self.assertNotIn("--force", pasos[0].comando)

    def test_describir_muestra_el_comando(self):
        pasos, _ = self._plan("Linux", "pacman", ["rclone"])
        texto = dep.describir(pasos)
        self.assertIn("pacman -S", texto)
        self.assertIn("contraseña", texto)

    def test_ejecutar_informa_si_falla(self):
        lineas = []
        res = dep.ejecutar([dep.Paso([sys.executable, "-c", "print('hola'); raise SystemExit(3)"], ["prueba"])],
                           lineas.append)
        self.assertFalse(res[0][1])
        self.assertIn("hola\n", lineas)

    def test_requisitos_por_sistema(self):
        for so in ("Linux", "Windows", "macOS"):
            with mock.patch.object(plataforma, "NOMBRE_SO", so):
                claves = {r.clave for r in dep.requisitos()}
            self.assertTrue({"7z", "rclone", "tk", "gui", "ia"} <= claves)
            self.assertEqual("send2trash" in claves, so != "Linux")


class SinIA(unittest.TestCase):
    def test_el_nucleo_anda_sin_los_conectores(self):
        with mock.patch.object(ia, "conectores", return_value=None):
            self.assertFalse(ia.disponible())
            ok, msg = ia.probar({"proveedor": "anthropic"})
            self.assertFalse(ok)
            self.assertIn("zipeadito-ia", msg)
            with self.assertRaises(RuntimeError):
                ia.clasificar({}, {"proveedor": "anthropic"})

    def test_cli_ia_sin_conectores_avisa(self):
        from zipeadito import cli
        with mock.patch.object(ia, "conectores", return_value=None), \
             mock.patch.dict(os.environ, {"ZIPEADITO_CONFIG": tempfile.mkdtemp()}):
            self.assertEqual(cli.main(["ia", "--probar"]), 1)


if __name__ == "__main__":
    unittest.main()
