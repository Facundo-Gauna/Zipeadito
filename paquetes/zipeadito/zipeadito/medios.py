"""Achicar imágenes, recomprimir videos y pasar audio sin comprimir a FLAC (opcional)."""
from __future__ import annotations

import json
import os
import shutil
import stat
import tempfile
from dataclasses import dataclass

from zipeadito import reglas, util
from zipeadito.config import registrar
from zipeadito.util import Preguntas, dentro_de, estado, amarillo, gris, hay, humano, negrita, rojo, verde

try:
    from PIL import Image, ImageOps
except ImportError:  # Pillow es opcional; si no está se usa ImageMagick
    Image = None

GANANCIA_MINIMA = 0.9  # solo se reemplaza si el nuevo pesa menos del 90% del original


@dataclass
class Candidato:
    ruta: str
    tam: int
    clase: str  # imagen | video | audio


def buscar(raiz: str, proyectos: list[str], incluir_proyectos: bool, min_imagen: int,
           min_video: int) -> list[Candidato]:
    raiz = os.path.realpath(os.path.expanduser(raiz))
    proyectos = [os.path.realpath(p) for p in proyectos]
    dev = os.stat(raiz).st_dev
    out, pila = [], [raiz]
    while pila:
        actual = pila.pop()
        util.punto_de_pausa()
        if not incluir_proyectos and any(dentro_de(actual, p) for p in proyectos):
            continue
        try:
            with os.scandir(actual) as it:
                entradas = list(it)
        except OSError:
            continue
        nombres = {e.name for e in entradas}
        for e in entradas:
            try:
                st = estado(e)
            except OSError:
                continue
            if stat.S_ISDIR(st.st_mode):
                if (st.st_dev == dev and not e.name.startswith(".")
                        and not reglas.ignorar(e.name)
                        and not reglas.no_entrar(e.name, actual, nombres)):
                    pila.append(e.path)
                continue
            if not stat.S_ISREG(st.st_mode):
                continue
            ext = reglas.extension(e.name)
            if ext in reglas.IMAGENES and st.st_size >= min_imagen:
                out.append(Candidato(e.path, st.st_size, "imagen"))
            elif ext in reglas.VIDEOS and st.st_size >= min_video:
                out.append(Candidato(e.path, st.st_size, "video"))
            elif ext in reglas.AUDIO_SIN_COMPRIMIR:
                out.append(Candidato(e.path, st.st_size, "audio"))
    out.sort(key=lambda c: c.tam, reverse=True)
    return out


# --- imágenes -------------------------------------------------------------------

def _destino_imagen(ruta: str, convertir: bool) -> str:
    base, ext = os.path.splitext(ruta)
    if convertir and ext.lower() in (".bmp", ".tif", ".tiff"):
        return base + ".png"   # sin pérdida
    return ruta


def procesar_imagen(ruta: str, lado_maximo: int, calidad: int, convertir: bool, tmpdir: str) -> str | None:
    """Devuelve la ruta de un temporal más chico, o None si no conviene."""
    destino = _destino_imagen(ruta, convertir)
    ext = os.path.splitext(destino)[1].lower()
    tmp = os.path.join(tmpdir, "img" + ext)
    if Image is not None:
        with Image.open(ruta) as im:
            im = ImageOps.exif_transpose(im)
            # el EXIF después de enderezar: sin la marca de giro, así no se vuelve a girar al abrirla
            exif = im.getexif().tobytes() if im.getexif() else None
            if max(im.size) > lado_maximo:
                im.thumbnail((lado_maximo, lado_maximo), Image.LANCZOS)
            if ext in (".jpg", ".jpeg"):
                if im.mode not in ("RGB", "L"):
                    im = im.convert("RGB")
                kw = {"exif": exif} if exif else {}
                im.save(tmp, "JPEG", quality=calidad, optimize=True, progressive=True, **kw)
            elif ext == ".png":
                im.save(tmp, "PNG", optimize=True)
            elif ext == ".webp":
                im.save(tmp, "WEBP", quality=calidad, method=6)
            else:
                im.save(tmp)
    else:
        # en Windows «convert» es otro programa del sistema (convierte discos), no ImageMagick
        magick = hay("magick") or (None if os.name == "nt" else hay("convert"))
        if not magick:
            raise RuntimeError("necesito python-pillow o imagemagick para tocar imágenes")
        r = util.correr([magick, ruta, "-auto-orient", "-resize", f"{lado_maximo}x{lado_maximo}>",
                            "-quality", str(calidad), tmp], capture_output=True)
        if r.returncode != 0:
            raise RuntimeError(r.stderr.decode(errors="replace").strip())
    if os.path.getsize(tmp) < os.path.getsize(ruta) * GANANCIA_MINIMA:
        return tmp
    return None


# --- video y audio (ffmpeg) -------------------------------------------------------

def _probe(ruta: str) -> dict:
    r = util.correr([hay("ffprobe") or "ffprobe", "-v", "error", "-print_format", "json", "-show_format",
                        "-show_streams", ruta], capture_output=True, text=True)
    return json.loads(r.stdout or "{}")


def _duracion(info: dict) -> float:
    try:
        return float(info["format"]["duration"])
    except (KeyError, ValueError):
        return 0.0


# Audio que los reproductores de todos lados aceptan dentro de un .mp4.
AUDIO_PARA_MP4 = {"aac", "mp3", "ac3", "eac3", "alac"}


def procesar_video(ruta: str, codec: str, crf: int, tmpdir: str) -> str | None:
    info = _probe(ruta)
    videos = [s for s in info.get("streams", []) if s.get("codec_type") == "video"]
    if not videos or videos[0].get("codec_name") in ("hevc", "av1", "vp9"):
        return None  # ya está en un códec moderno
    ext = os.path.splitext(ruta)[1].lower()
    salida_ext = ".mp4" if ext in (".mp4", ".mov", ".m4v") else ".mkv"
    tmp = os.path.join(tmpdir, "video" + salida_ext)
    base = [hay("ffmpeg") or "ffmpeg", "-nostdin", "-v", "error", "-y", "-i", ruta, "-map", "0", "-c:v", codec,
            "-crf", str(crf), "-preset", "medium", "-c:s", "copy"]
    if codec == "libx265" and salida_ext == ".mp4":
        base += ["-tag:v", "hvc1"]  # para que lo abran los reproductores de Apple/Windows
    audios = [s.get("codec_name") for s in info.get("streams", []) if s.get("codec_type") == "audio"]
    opciones = [["-c:a", "copy"], ["-c:a", "aac", "-b:a", "160k"]]
    if salida_ext == ".mp4" and any(a not in AUDIO_PARA_MP4 for a in audios):
        # PCM y otros entran en el .mp4 pero muchos reproductores después no lo suenan
        opciones = opciones[1:]
    for audio in opciones:
        r = util.correr(base + audio + [tmp], capture_output=True)
        if r.returncode == 0:
            break
    else:
        raise RuntimeError(r.stderr.decode(errors="replace").strip()[-300:])
    if abs(_duracion(_probe(tmp)) - _duracion(info)) > 1.0:
        raise RuntimeError("la duración del video nuevo no coincide; dejo el original")
    if os.path.getsize(tmp) < os.path.getsize(ruta) * GANANCIA_MINIMA:
        return tmp
    return None


def procesar_audio(ruta: str, tmpdir: str) -> str | None:
    tmp = os.path.join(tmpdir, "audio.flac")
    r = util.correr([hay("ffmpeg") or "ffmpeg", "-nostdin", "-v", "error", "-y", "-i", ruta, "-c:a", "flac",
                        "-compression_level", "8", tmp], capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.decode(errors="replace").strip()[-300:])
    if abs(_duracion(_probe(tmp)) - _duracion(_probe(ruta))) > 0.5:
        raise RuntimeError("la duración no coincide; dejo el original")
    return tmp if os.path.getsize(tmp) < os.path.getsize(ruta) * GANANCIA_MINIMA else None


def _reemplazar(original: str, tmp: str, destino: str) -> int:
    """Pone el nuevo archivo en su lugar y devuelve los bytes ahorrados."""
    antes = os.path.getsize(original)
    st = os.stat(original)
    shutil.move(tmp, destino + ".zipeadito-tmp")
    os.utime(destino + ".zipeadito-tmp", (st.st_atime, st.st_mtime))
    os.replace(destino + ".zipeadito-tmp", destino)
    if destino != original:
        os.remove(original)
    registrar("medio-optimizado", f"{original} -> {destino}")
    return antes - os.path.getsize(destino)


def optimizar(cands: list[Candidato], cfg: dict, preg: Preguntas, clases: set[str],
              convertir: bool) -> int:
    ahorro = 0
    titulos = {
        "imagen": ("imágenes", f"Se achican a {cfg['lado_maximo']}px de lado como máximo y se "
                   f"recomprimen (JPEG calidad {cfg['calidad_jpeg']}). Es con pérdida: no se puede deshacer."),
        "video": ("videos", f"Se recodifican con {cfg['codec_video']} CRF {cfg['crf_video']}. "
                  "Es con pérdida y lento (minutos por video). No se puede deshacer."),
        "audio": ("audios WAV/AIFF", "Se pasan a FLAC, sin pérdida de calidad."),
    }
    for clase in ("imagen", "audio", "video"):
        grupo = [c for c in cands if c.clase == clase]
        if clase not in clases or not grupo:
            continue
        if clase in ("video", "audio") and not (hay("ffmpeg") and hay("ffprobe")):
            print(amarillo(f"Salteo {titulos[clase][0]}: falta ffmpeg (sudo pacman -S ffmpeg)."))
            continue
        nombre, aviso = titulos[clase]
        print(negrita(f"\n{len(grupo)} {nombre}, {humano(sum(c.tam for c in grupo))} en total"))
        for c in grupo[:15]:
            print(gris(f"   {humano(c.tam):>9}  {c.ruta}"))
        if len(grupo) > 15:
            print(gris(f"   … y {len(grupo) - 15} más"))
        print(amarillo(aviso))
        if preg.simular or not preg.si_no("¿Proceso todo este grupo?"):
            continue
        for c in grupo:
            util.punto_de_pausa()
            with tempfile.TemporaryDirectory(prefix="zipeadito-") as tmpdir:
                try:
                    if clase == "imagen":
                        tmp = procesar_imagen(c.ruta, cfg["lado_maximo"], cfg["calidad_jpeg"], convertir, tmpdir)
                        destino = _destino_imagen(c.ruta, convertir)
                    elif clase == "video":
                        print(gris(f"   recodificando {os.path.basename(c.ruta)}…"))
                        tmp = procesar_video(c.ruta, cfg["codec_video"], cfg["crf_video"], tmpdir)
                        ext = os.path.splitext(tmp or "")[1] or os.path.splitext(c.ruta)[1]
                        destino = os.path.splitext(c.ruta)[0] + ext
                    else:
                        tmp = procesar_audio(c.ruta, tmpdir)
                        destino = os.path.splitext(c.ruta)[0] + ".flac"
                    if tmp is None:
                        print(gris(f"   sin ganancia: {os.path.basename(c.ruta)}"))
                        continue
                    if destino != c.ruta and os.path.exists(destino):
                        print(amarillo(f"   ya existe {destino}, salteo"))
                        continue
                    a = _reemplazar(c.ruta, tmp, destino)
                    ahorro += a
                    print(verde(f"   -{humano(a)}  {os.path.basename(destino)}"))
                except Exception as e:  # un archivo raro no frena el resto
                    print(rojo(f"   error con {c.ruta}: {e}"))
    if ahorro:
        print(negrita(verde(f"Ahorro en medios: {humano(ahorro)}")))
    return ahorro
