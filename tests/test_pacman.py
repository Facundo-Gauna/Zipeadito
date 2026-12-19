"""Paquetes de pacman (huérfanos, tamaños, listar, desinstalar) y las cachés nuevas de Linux."""
import contextlib
import io
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

try:
    from tests import _rutas  # noqa: F401
except ImportError:
    import _rutas  # noqa: F401

from zipeadito import caches, cli, config, pacman, plataforma
from zipeadito.util import Preguntas, parse_seleccion

QI = """Name            : alfa
Version         : 1.0-1
Installed Size  : 9.59 MiB

Name            : beta
Installed Size  : 1,5 KiB

Name            : gamma
Installed Size  : 2.00 GiB

Name            : delta
Installed Size  : 300.00 B
"""


class PacmanFalso:
    """Reemplaza subprocess.run en pacman.py: responde según el comando y apunta lo que se llamó."""

    def __init__(self, orfanos="", explicitos="alfa\ngamma\n", foraneos="delta\n"):
        self.llamadas = []
        self.orfanos, self.explicitos, self.foraneos = orfanos, explicitos, foraneos

    def __call__(self, cmd, *a, **k):
        self.llamadas.append(list(cmd))
        nombre = os.path.basename(cmd[0])
        sal = ""
        if nombre == "pacman":
            if cmd[1] == "-Qdtq":
                sal = self.orfanos
            elif cmd[1] == "-Qeq":
                sal = self.explicitos
            elif cmd[1] == "-Qmq":
                sal = self.foraneos
            elif cmd[1] == "-Qi":
                pedidos = cmd[2:]
                bloques = QI.strip().split("\n\n")
                sal = "\n\n".join(b for b in bloques if not pedidos or b.split()[2] in pedidos)
        elif nombre == "find":
            sal = "/etc/fstab.pacnew\n/etc/x.pacsave\n"
        return subprocess.CompletedProcess(cmd, 0, sal, "")

    def con(self, *prefijo):
        return [c for c in self.llamadas if c[1:1 + len(prefijo)] == list(prefijo)]


def con_pacman(falso, hay=True):
    f = lambda p: f"/usr/bin/{p}" if hay else None  # noqa: E731
    return (mock.patch.object(pacman.subprocess, "run", falso), mock.patch.object(pacman, "hay", f),
            mock.patch.object(caches, "hay", f))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        p = mock.patch.object(config, "RUTA_REGISTRO", os.path.join(self.tmp, "r.log"))
        p.start()
        self.addCleanup(p.stop)

    def correr(self, falso, *args, hay=True, entradas=()):
        salida = io.StringIO()
        resp = iter(entradas)
        parches = con_pacman(falso, hay) + (mock.patch("builtins.input", lambda *_: next(resp)),)
        with contextlib.ExitStack() as st:
            for p in parches:
                st.enter_context(p)
            self.mock_correr = st.enter_context(mock.patch.object(pacman, "correr_mostrando", return_value=0))
            with contextlib.redirect_stdout(salida):
                codigo = cli.main(list(args))
        return codigo, salida.getvalue()


class Tamanos(unittest.TestCase):
    def test_parsea_unidades_y_coma_decimal(self):
        falso = PacmanFalso()
        with mock.patch.object(pacman.subprocess, "run", falso), mock.patch.object(pacman, "hay", lambda p: "/x/" + p):
            t = pacman.tamanos()
        self.assertEqual(t["alfa"], int(9.59 * 1024 ** 2))
        self.assertEqual(t["beta"], int(1.5 * 1024))
        self.assertEqual(t["gamma"], 2 * 1024 ** 3)
        self.assertEqual(t["delta"], 300)

    def test_usa_idioma_c(self):
        visto = {}

        def run(cmd, *a, **k):
            visto.update(k.get("env") or {})
            return subprocess.CompletedProcess(cmd, 0, QI, "")
        with mock.patch.object(pacman.subprocess, "run", run), mock.patch.object(pacman, "hay", lambda p: "/x/" + p):
            pacman.tamanos(["alfa"])
        self.assertEqual(visto.get("LC_ALL"), "C")

    def test_listar_tipos(self):
        with mock.patch.object(pacman.subprocess, "run", PacmanFalso()), mock.patch.object(pacman, "hay", lambda p: "/x/" + p):
            filas = pacman.listar()
        self.assertEqual([f[0] for f in filas], ["gamma", "alfa", "beta", "delta"])  # de mayor a menor
        por = {f[0]: f for f in filas}
        self.assertEqual(por["gamma"][2:], (True, False))    # explícito
        self.assertEqual(por["beta"][2:], (False, False))    # dependencia
        self.assertEqual(por["delta"][2:], (False, True))    # AUR


class ParseSeleccion(unittest.TestCase):
    def test_rangos_y_lista(self):
        self.assertEqual(parse_seleccion("1,3,5-7", 10), [1, 3, 5, 6, 7])

    def test_fuera_de_rango_se_ignora(self):
        self.assertEqual(parse_seleccion("0,2,99,4-12", 5), [2, 4, 5])

    def test_basura_se_ignora(self):
        self.assertEqual(parse_seleccion("x, 2 ,,a-b,3-", 5), [2])
        self.assertEqual(parse_seleccion("", 5), [])


class Orfanos(unittest.TestCase):
    def _catalogo(self, falso, hay=True):
        with contextlib.ExitStack() as st:
            for p in con_pacman(falso, hay):
                st.enter_context(p)
            return caches.catalogo()

    @unittest.skipUnless(plataforma.ES_LINUX, "pacman es de Linux")
    def test_aparece_con_pacman_y_huerfanos(self):
        cat = self._catalogo(PacmanFalso(orfanos="alfa\nbeta\n"))
        o = [c for c in cat if "huérfanos" in c.nombre.lower()]
        self.assertEqual(len(o), 1)
        self.assertIn("alfa", o[0].comando)
        self.assertIn("beta", o[0].comando)
        self.assertIn("-Rns", o[0].comando)
        self.assertIn("alfa", o[0].nota)
        self.assertTrue(o[0].disponible())
        self.assertEqual(caches.medir(o[0])[0], int(9.59 * 1024 ** 2) + int(1.5 * 1024))

    @unittest.skipUnless(plataforma.ES_LINUX, "pacman es de Linux")
    def test_no_aparece_sin_huerfanos(self):
        cat = self._catalogo(PacmanFalso(orfanos=""))
        self.assertFalse([c for c in cat if "huérfanos" in c.nombre.lower()])

    @unittest.skipUnless(plataforma.ES_LINUX, "pacman es de Linux")
    def test_no_aparece_sin_pacman(self):
        falso = PacmanFalso(orfanos="alfa\n")
        cat = self._catalogo(falso, hay=False)
        self.assertFalse([c for c in cat if "huérfanos" in c.nombre.lower()])
        self.assertEqual(falso.llamadas, [])


class CachesNuevas(unittest.TestCase):
    @unittest.skipUnless(plataforma.ES_LINUX, "rutas de Linux")
    def test_estan_en_el_catalogo(self):
        with mock.patch.object(caches, "hay", lambda p: None):
            cat = {c.nombre: c for c in caches.catalogo()}
        buscadas = {"shaders": "mesa_shader_cache", "navegadores": "mozilla", "JetBrains": "JetBrains",
                    "wine": "wine", "HuggingFace": "huggingface", "pub": ".pub-cache"}
        for clave, ruta in buscadas.items():
            hallada = [c for n, c in cat.items() if clave.lower() in n.lower()]
            self.assertTrue(hallada, clave)
            self.assertTrue(any(ruta in r for r in hallada[0].rutas), clave)
        self.assertIn("navegador", next(c for n, c in cat.items() if "navegadores" in n.lower()).nota)
        core = next(c for n, c in cat.items() if "coredump" in n.lower())
        self.assertEqual(core.comando[0], "sudo")
        self.assertIn("/var/lib/systemd/coredump", core.comando)
        self.assertTrue(core.admin)

    def test_las_de_antes_siguen_igual(self):
        with mock.patch.object(caches, "hay", lambda p: None):
            cat = {c.nombre: c for c in caches.catalogo()}
        npm = cat["npm"]
        self.assertEqual(npm.comando, ["npm", "cache", "clean", "--force"])
        self.assertEqual(npm.programa, "npm")
        if plataforma.ES_LINUX:
            pac = cat["Paquetes descargados de pacman"]
            self.assertEqual(pac.comando, ["sudo", "pacman", "-Sc", "--noconfirm"])
            self.assertTrue(pac.admin)


class ComandoPaquetes(Base):
    def test_lista_con_nombres_tamanos_y_tipos(self):
        codigo, sal = self.correr(PacmanFalso(), "paquetes")
        self.assertEqual(codigo, 0)
        for x in ("alfa", "beta", "gamma", "delta", "2.0 GB", "9.6 MB", "1.5 KB", "300 B",
                  "explícito", "dependencia", "AUR"):
            self.assertIn(x, sal)
        self.assertIn("4 paquetes", sal)
        self.assertIn(".pacnew", sal)
        self.assertIn("/etc/fstab.pacnew", sal)

    def test_n_y_explicitos(self):
        _, sal = self.correr(PacmanFalso(), "paquetes", "-n", "1")
        self.assertIn("gamma", sal)
        self.assertNotIn("beta", sal)
        _, sal = self.correr(PacmanFalso(), "paquetes", "--explicitos")
        self.assertIn("alfa", sal)
        self.assertNotIn("beta", sal)

    def test_sin_pacman_mensaje_y_codigo_1(self):
        falso = PacmanFalso()
        codigo, sal = self.correr(falso, "paquetes", hay=False)
        self.assertEqual(codigo, 1)
        self.assertIn("pacman", sal)
        self.assertEqual(falso.llamadas, [])

    def test_simular_no_desinstala(self):
        falso = PacmanFalso()
        codigo, sal = self.correr(falso, "paquetes", "--desinstalar", "--simular", entradas=["1,3", "s"])
        self.assertEqual(codigo, 0)
        self.assertEqual(falso.con("-Rns"), [])
        self.mock_correr.assert_not_called()
        self.assertIn("-Rns", sal)

    def test_desinstala_exactamente_lo_elegido(self):
        falso = PacmanFalso()
        codigo, _ = self.correr(falso, "paquetes", "--desinstalar", entradas=["1,3", "s"])
        self.assertEqual(codigo, 0)
        self.mock_correr.assert_called_once()
        cmd = self.mock_correr.call_args[0][0]
        self.assertIn(os.path.basename(cmd[0]), ("pkexec", "sudo"))
        self.assertEqual(os.path.basename(cmd[1]), "pacman")
        self.assertEqual([x for x in cmd[2:] if x != "--noconfirm"], ["-Rns", "gamma", "beta"])

    def test_si_no_confirma_no_llama_a_nada(self):
        falso = PacmanFalso()
        codigo, _ = self.correr(falso, "paquetes", "--desinstalar", entradas=["1,3", "n"])
        self.assertEqual(codigo, 0)
        self.mock_correr.assert_not_called()

    def test_sin_seleccion_no_llama_a_nada(self):
        codigo, _ = self.correr(PacmanFalso(), "paquetes", "--desinstalar", entradas=["zzz"])
        self.assertEqual(codigo, 0)
        self.mock_correr.assert_not_called()



class SinTerminal(unittest.TestCase):
    def test_en_la_ventana_usa_pkexec_y_noconfirm(self):
        from zipeadito import caches
        llamados = []
        with mock.patch.object(caches, "comando_real", return_value=["/usr/bin/pkexec", "/usr/bin/pacman", "-Rns", "a", "b"]), \
                mock.patch.object(pacman, "correr_mostrando", lambda cmd: llamados.append(cmd) or 0), \
                mock.patch.object(pacman, "registrar"):
            self.assertTrue(pacman.desinstalar(["a", "b"], Preguntas()))
        self.assertEqual(llamados, [["/usr/bin/pkexec", "/usr/bin/pacman", "-Rns", "--noconfirm", "a", "b"]])


if __name__ == "__main__":
    unittest.main()


class MedirPaccache(unittest.TestCase):
    """La caché de pacman se mide con lo que paccache dice que liberaría, no con la carpeta entera."""

    def _medir(self, salida):
        c = caches.Cache("x", ["/var/cache/pacman/pkg"], ["sudo", "paccache", "-rk1"],
                         medir_con=["paccache", "-dk1"])
        r = subprocess.CompletedProcess([], 0, stdout=salida, stderr="")
        with mock.patch.object(caches, "hay", return_value="/usr/bin/paccache"), \
                mock.patch.object(caches.subprocess, "run", return_value=r):
            return caches.medir(c)

    def test_lee_disk_space_saved(self):
        self.assertEqual(self._medir("\n==> finished dry run: 453 candidates (disk space saved: 4.14 GiB)\n"),
                         (int(4.14 * 1024**3), ""))
        self.assertEqual(self._medir("==> finished dry run: 8 candidates (disk space saved: 464.02 MiB)"),
                         (int(464.02 * 1024**2), ""))

    def test_nada_para_borrar(self):
        self.assertEqual(self._medir("==> no candidate packages found for pruning"), (0, ""))

    @unittest.skipUnless(plataforma.ES_LINUX, "pacman es de Linux")
    def test_las_entradas_de_paccache_se_miden_con_paccache(self):
        with mock.patch.object(caches, "hay", side_effect=lambda p: f"/usr/bin/{p}"):
            entradas = {c.nombre: c for c in caches.catalogo()}
        self.assertEqual(entradas["Paquetes descargados de pacman"].medir_con, ["paccache", "-dk1"])
        self.assertEqual(entradas["Paquetes de pacman ya desinstalados"].medir_con, ["paccache", "-duk0"])
