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


if __name__ == "__main__":
    unittest.main()
