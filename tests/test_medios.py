"""Achicar fotos y videos con archivos de verdad (cuando están Pillow, ImageMagick o ffmpeg)."""
import os
import shutil
import tempfile
import unittest
from unittest import mock

try:
    from tests import _rutas  # noqa: F401
except ImportError:
    import _rutas  # noqa: F401

from zipeadito import medios, util

MAGICK = util.hay("magick") or (None if os.name == "nt" else util.hay("convert"))
FFMPEG = util.hay("ffmpeg") and util.hay("ffprobe")


class Fotos(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)

    @unittest.skipIf(medios.Image is None, "hace falta Pillow")
    def test_foto_girada_del_celular_no_queda_de_costado(self):
        from PIL import Image
        im = Image.effect_noise((4000, 3000), 80).convert("RGB")
        exif = Image.Exif()
        exif[0x0112] = 6            # «girar 90°», como guardan muchos celulares
        exif[0x010F] = "Celular"
        ruta = os.path.join(self.tmp, "foto.jpg")
        im.save(ruta, quality=100, exif=exif)
        nuevo = medios.procesar_imagen(ruta, 2560, 85, False, self.tmp)
        self.assertIsNotNone(nuevo)
        with Image.open(nuevo) as r:
            self.assertEqual(r.size, (1920, 2560))          # ya enderezada
            self.assertIn(r.getexif().get(0x0112), (None, 1))  # y sin la marca de giro
            self.assertEqual(r.getexif().get(0x010F), "Celular")  # el resto del EXIF queda

    @unittest.skipUnless(MAGICK, "hace falta ImageMagick")
    def test_sin_pillow_usa_imagemagick(self):
        ruta = os.path.join(self.tmp, "captura.png")
        r = util.correr([MAGICK, "-size", "3000x2000", "plasma:", ruta], capture_output=True)
        self.assertEqual(r.returncode, 0)
        with mock.patch.object(medios, "Image", None):
            nuevo = medios.procesar_imagen(ruta, 1000, 85, False, self.tmp)
        self.assertIsNotNone(nuevo)
        self.assertLess(os.path.getsize(nuevo), os.path.getsize(ruta))

    def test_en_windows_no_confunde_convert_con_imagemagick(self):
        ruta = os.path.join(self.tmp, "a.png")
        with open(ruta, "wb") as f:
            f.write(b"x" * 2000)
        llamado = []
        with mock.patch.object(medios, "Image", None), mock.patch.object(medios.os, "name", "nt"), \
                mock.patch.object(medios, "hay", side_effect=lambda p: None if p == "magick" else "/x/" + p), \
                mock.patch.object(medios.util, "correr", side_effect=lambda *a, **k: llamado.append(a)):
            with self.assertRaises(RuntimeError):
                medios.procesar_imagen(ruta, 1000, 85, False, self.tmp)
        self.assertEqual(llamado, [])


@unittest.skipUnless(FFMPEG, "hace falta ffmpeg")
class Videos(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)

    def _video(self, nombre, audio):
        ruta = os.path.join(self.tmp, nombre)
        r = util.correr(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=25",
                         "-f", "lavfi", "-i", "sine=frequency=440", "-t", "3", "-c:v", "libx264", "-crf", "5",
                         *audio, ruta], capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return ruta

    def _codecs(self, ruta):
        info = medios._probe(ruta)
        return {s["codec_type"]: s["codec_name"] for s in info["streams"]}

    def test_mov_con_audio_pcm_queda_mp4_con_aac(self):
        ruta = self._video("clase.mov", ["-c:a", "pcm_s16le"])
        nuevo = medios.procesar_video(ruta, "libx265", 28, self.tmp)
        self.assertTrue(nuevo.endswith(".mp4"))
        self.assertEqual(self._codecs(nuevo), {"video": "hevc", "audio": "aac"})

    def test_audio_aac_se_copia_tal_cual(self):
        ruta = self._video("viaje.mp4", ["-c:a", "aac", "-b:a", "96k"])
        nuevo = medios.procesar_video(ruta, "libx265", 28, self.tmp)
        self.assertEqual(self._codecs(nuevo), {"video": "hevc", "audio": "aac"})
        self.assertEqual(medios._probe(nuevo)["streams"][0]["codec_tag_string"], "hvc1")

    def test_ya_en_hevc_no_se_toca(self):
        ruta = self._video("ya.mkv", ["-c:a", "aac"])
        hevc = medios.procesar_video(ruta, "libx265", 28, self.tmp)
        self.assertIsNone(medios.procesar_video(hevc, "libx265", 28, self.tmp))


@unittest.skipUnless(medios.Image is not None or MAGICK, "hace falta Pillow o ImageMagick")
class DesdeLaLineaDeComandos(unittest.TestCase):
    def test_modo_prueba_no_toca_y_despues_achica_solo_lo_de_afuera_de_proyectos(self):
        import contextlib
        import io
        from zipeadito import cli, config
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        fotos = os.path.join(tmp, "fotos")
        proyecto = os.path.join(tmp, "web")
        os.makedirs(fotos)
        os.makedirs(os.path.join(proyecto, "img"))
        with open(os.path.join(proyecto, "package.json"), "w") as f:
            f.write("{}")
        grande = os.path.join(fotos, "playa.png")
        del_proyecto = os.path.join(proyecto, "img", "logo.png")
        for ruta in (grande, del_proyecto):
            _foto(ruta)
        antes = os.path.getsize(grande)
        antes_proyecto = os.path.getsize(del_proyecto)
        cfg = os.path.join(tmp, "config.toml")

        def correr(*extra, respuesta="s"):
            with mock.patch("builtins.input", return_value=respuesta), \
                    mock.patch.object(config, "RUTA_REGISTRO", os.path.join(tmp, "registro.log")), \
                    contextlib.redirect_stdout(io.StringIO()) as salida:
                codigo = cli.main(["--config", cfg, "medios", tmp, "--imagenes", "--min-imagen", "10K",
                                   "--lado", "800", *extra])
            return codigo, salida.getvalue()

        self.assertEqual(correr("--simular")[0], 0)
        self.assertEqual(os.path.getsize(grande), antes)
        self.assertEqual(correr(respuesta="n")[0], 0)
        self.assertEqual(os.path.getsize(grande), antes)
        codigo, salida = correr()
        self.assertEqual(codigo, 0, salida)
        self.assertLess(os.path.getsize(grande), antes)
        self.assertEqual(os.path.getsize(del_proyecto), antes_proyecto)  # dentro de un proyecto no se toca
        self.assertEqual(correr("--videos")[0], 0)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["--config", cfg, "medios", tmp]), 2)  # sin decir qué, no hace nada


def _foto(ruta):
    """Una imagen grande de 3000×2000 con ruido, que se achica bien."""
    if medios.Image is not None:
        medios.Image.effect_noise((3000, 2000), 60).convert("RGB").save(ruta)
    else:
        util.correr([MAGICK, "-size", "3000x2000", "plasma:", ruta], capture_output=True)


if __name__ == "__main__":
    unittest.main()
