"""Comprimir una carpeta por vez, eligiendo el formato según el contenido, y verificar."""
from __future__ import annotations

import hashlib
import lzma
import os
import stat
import subprocess
import tarfile
import tempfile
import zipfile
from dataclasses import dataclass
from functools import cache

from zipeadito import plataforma, reglas, util
from zipeadito.config import registrar
from zipeadito.util import hay

try:  # Python 3.14+ trae zstd en la biblioteca estándar (sirve en Windows y Mac sin instalar nada)
    from compression import zstd as _zstd_py
except ImportError:
    _zstd_py = None

FORMATOS = ("tar.zst", "7z", "zip", "tar.xz", "tar")
NIVELES = ("rapido", "normal", "alto", "maximo")

_ZSTD = {"rapido": ["-3"], "normal": ["-9"], "alto": ["-19", "--long=27"],
         "maximo": ["--ultra", "-22", "--long=27"]}
_7Z = {"rapido": "-mx=3", "normal": "-mx=5", "alto": "-mx=7", "maximo": "-mx=9"}
_XZ = {"rapido": 2, "normal": 6, "alto": 9, "maximo": 9 | lzma.PRESET_EXTREME}
_ZSTD_NIVEL = {"rapido": 3, "normal": 9, "alto": 19, "maximo": 22}


@cache
def _tar_zstd_cli() -> tuple[str, str] | None:
    """(tar, zstd) si están GNU tar y zstd: es lo más rápido (usa todos los núcleos)."""
    tar, zstd = plataforma.tar_gnu(), hay("zstd")
    return (tar, zstd) if tar and zstd else None


def zstd_disponible() -> bool:
    return bool(_tar_zstd_cli() or _zstd_py)


def _opciones_zstd(nivel: str) -> dict:
    P = _zstd_py.CompressionParameter
    op = {P.compression_level: _ZSTD_NIVEL[nivel], P.nb_workers: max(1, (os.cpu_count() or 2) - 1)}
    if nivel in ("alto", "maximo"):  # igual que --long=27 del comando zstd
        op[P.enable_long_distance_matching] = 1
        op[P.window_log] = 27
    return op


@dataclass
class Plan:
    formato: str
    nivel: str
    motivo: str
    ratio_estimado: float | None = None   # tamaño final / original, aproximado


@dataclass
class Entrada:
    rel: str      # ruta relativa al padre de la carpeta (empieza con el nombre de la carpeta)
    tipo: str     # f (archivo), d (carpeta), l (enlace)
    tam: int


def listar(carpeta: str, excluir: set[str] | None = None) -> list[Entrada]:
    """Lista todo lo que irá al archivo. `excluir` = rutas absolutas a dejar afuera."""
    carpeta = os.path.realpath(carpeta)
    padre = os.path.dirname(carpeta)
    excluir = {os.path.realpath(e) for e in (excluir or set())}
    out = [Entrada(os.path.basename(carpeta), "d", 0)]
    pila = [carpeta]
    while pila:
        actual = pila.pop()
        with os.scandir(actual) as it:
            for e in sorted(it, key=lambda x: x.name):
                if e.path in excluir:
                    continue
                st = e.stat(follow_symlinks=False)
                if stat.S_ISDIR(st.st_mode) and e.is_junction():
                    continue  # unión de Windows: como un enlace, no la sigo
                rel = os.path.relpath(e.path, padre).replace(os.sep, "/")  # en el archivo siempre "/"
                if stat.S_ISLNK(st.st_mode):
                    out.append(Entrada(rel, "l", 0))
                elif stat.S_ISDIR(st.st_mode):
                    out.append(Entrada(rel, "d", 0))
                    pila.append(e.path)
                elif stat.S_ISREG(st.st_mode):
                    out.append(Entrada(rel, "f", st.st_size))
    return out


def estimar_ratio(carpeta: str, entradas: list[Entrada], muestra_max: int = 6 * 1024**2) -> float:
    """Comprime una muestra en memoria para estimar cuánto va a achicar (aprox.)."""
    padre = os.path.dirname(os.path.realpath(carpeta))
    archivos = [e for e in entradas if e.tipo == "f" and e.tam > 0]
    total = sum(e.tam for e in archivos)
    if not total:
        return 1.0
    comprimibles = [e for e in archivos if not reglas.ya_comprimido(e.rel)]
    bytes_media = total - sum(e.tam for e in comprimibles)
    if not comprimibles:
        return 1.0
    paso = max(1, len(comprimibles) // 300)
    datos, leidos = bytearray(), 0
    for e in comprimibles[::paso]:
        if leidos >= muestra_max:
            break
        try:
            with open(os.path.join(padre, e.rel), "rb") as f:
                trozo = f.read(min(e.tam, 256 * 1024, muestra_max - leidos))
        except OSError:
            continue
        datos += trozo
        leidos += len(trozo)
    if not datos:
        return 1.0
    r = len(lzma.compress(bytes(datos), preset=1)) / len(datos)
    r = min(1.0, r * 0.9)  # zstd -19 / 7z suelen comprimir algo más que lzma -1
    comprimible = total - bytes_media
    return (comprimible * r + bytes_media) / total


def elegir(carpeta: str, entradas: list[Entrada], formato: str = "auto", nivel: str = "alto",
           para_windows: bool = False) -> Plan:
    archivos = [e for e in entradas if e.tipo == "f"]
    total = sum(e.tam for e in archivos) or 1
    media = sum(e.tam for e in archivos if reglas.ya_comprimido(e.rel))
    ratio = estimar_ratio(carpeta, entradas)
    if formato != "auto":
        return Plan(formato, nivel, "elegido a mano", ratio)
    if para_windows:
        if not hay("7z"):
            return Plan("zip", nivel, "para abrir en Windows (no hay 7z instalado)", ratio)
        return Plan("7z", nivel, "para abrir en Windows con 7-Zip o el Explorador", ratio)
    if not zstd_disponible():
        return Plan("tar.xz", nivel, "no encontré zstd (instalá zstd o usá Python 3.14+); "
                    "uso xz, que viene con Python", ratio)
    if media / total >= 0.8:
        return Plan("tar.zst", "rapido",
                    f"{media * 100 // total}% ya está comprimido (fotos, videos, zips): "
                    "solo lo empaqueto, comprimir fuerte no ahorraría casi nada", ratio)
    return Plan("tar.zst", nivel,
                "mayormente texto/código: zstd comprime muy bien, descomprime rápido "
                "y guarda permisos y enlaces de Linux", ratio)


def nombre_archivo(carpeta: str, formato: str) -> str:
    return f"{os.path.basename(os.path.realpath(carpeta))}.{formato}"


def comprimir(carpeta: str, destino: str, plan: Plan, excluir: set[str] | None = None) -> str:
    """Crea el archivo en `destino` (carpeta) y lo verifica. Devuelve su ruta.
    Mientras se escribe se llama `.nombre.partial`; si algo falla se borra."""
    carpeta = os.path.realpath(carpeta)
    padre = os.path.dirname(carpeta)
    os.makedirs(destino, exist_ok=True)
    final = os.path.join(destino, nombre_archivo(carpeta, plan.formato))
    if os.path.exists(final):
        raise FileExistsError(f"ya existe {final}; no lo piso")
    if os.path.commonpath([os.path.realpath(destino), carpeta]) == carpeta:
        raise ValueError("el destino no puede estar dentro de la carpeta a comprimir")
    parcial = os.path.join(destino, "." + os.path.basename(final) + ".partial")
    entradas = listar(carpeta, excluir)
    try:
        _crear(padre, entradas, parcial, plan)
        verificar(parcial, padre, entradas, plan.formato)
        os.rename(parcial, final)
    except BaseException:
        if os.path.exists(parcial):
            os.remove(parcial)
        raise
    registrar("comprimido", f"{carpeta} -> {final}")
    return final


def _esperar(*procs: subprocess.Popen) -> list[int]:
    """Espera a los programas; «Cancelar» los corta y «Pausar» los suspende (ver util)."""
    return util.esperar_procesos(*procs)


def _lista_nul(entradas: list[Entrada]) -> str:
    fd, ruta = tempfile.mkstemp(prefix="zipeadito-", suffix=".lista")
    with os.fdopen(fd, "wb") as f:
        for e in entradas:
            f.write(os.fsencode(e.rel) + b"\0")
    return ruta


def _crear(padre: str, entradas: list[Entrada], salida: str, plan: Plan) -> None:
    f = plan.formato
    if f == "tar.zst" and not _tar_zstd_cli():
        if _zstd_py is None:
            raise RuntimeError("para .tar.zst hace falta GNU tar + zstd o Python 3.14 o más nuevo")
        with open(salida, "wb") as crudo, \
                _zstd_py.ZstdFile(crudo, "w", options=_opciones_zstd(plan.nivel)) as z, \
                tarfile.open(fileobj=z, mode="w|", format=tarfile.PAX_FORMAT) as t:
            for e in entradas:
                util.punto_de_pausa()
                t.add(os.path.join(padre, e.rel), arcname=e.rel, recursive=False)
    elif f == "tar.zst":
        tar_bin, zstd_bin = _tar_zstd_cli()
        lista = _lista_nul(entradas)
        try:
            with open(salida, "wb") as out:
                tar = subprocess.Popen([tar_bin, "--create", "--file=-", "--directory", padre,
                                        "--null", "--no-recursion", "--files-from", lista],
                                       stdout=subprocess.PIPE)
                zst = subprocess.Popen([zstd_bin, "-q", "-T0", *_ZSTD[plan.nivel], "-c"],
                                       stdin=tar.stdout, stdout=out)
                tar.stdout.close()
                if _esperar(zst, tar) != [0, 0]:
                    raise RuntimeError("tar/zstd terminaron con error")
        finally:
            os.remove(lista)
    elif f == "7z":
        fd, lista = tempfile.mkstemp(prefix="zipeadito-", suffix=".lista")
        with os.fdopen(fd, "w", encoding="utf-8") as lf:
            for e in entradas:
                # 7z mete todo el contenido de una carpeta nombrada: solo listo
                # archivos, enlaces y carpetas vacías para respetar las exclusiones.
                if e.tipo != "d" or not os.listdir(os.path.join(padre, e.rel)):
                    lf.write(e.rel + "\n")
        try:
            with tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace") as err:
                proc = subprocess.Popen([hay("7z"), "a", "-t7z", _7Z[plan.nivel], "-m0=lzma2", "-ms=on", "-mmt=on",
                                         "-snl", "-scsUTF-8", "-bd", "-y", salida, f"@{lista}"],
                                        cwd=padre, stdout=subprocess.DEVNULL, stderr=err, stdin=subprocess.DEVNULL)
                codigo = _esperar(proc)[0]
                err.seek(0)
                error = err.read().strip()
        finally:
            os.remove(lista)
        if codigo != 0:
            raise RuntimeError(f"7z falló: {error}")
    elif f == "zip":
        with zipfile.ZipFile(salida, "w", allowZip64=True) as z:
            for e in entradas:
                util.punto_de_pausa()
                ruta = os.path.join(padre, e.rel)
                if e.tipo == "d":
                    z.write(ruta, e.rel + "/")
                elif e.tipo == "f":
                    if reglas.ya_comprimido(e.rel):
                        z.write(ruta, e.rel, compress_type=zipfile.ZIP_STORED)
                    else:
                        z.write(ruta, e.rel, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
                # los enlaces simbólicos no entran en zip
    elif f in ("tar.xz", "tar"):
        modo = "w:xz" if f == "tar.xz" else "w"
        kw = {"preset": _XZ[plan.nivel]} if f == "tar.xz" else {}
        with tarfile.open(salida, modo, format=tarfile.PAX_FORMAT, **kw) as t:
            for e in entradas:
                util.punto_de_pausa()
                t.add(os.path.join(padre, e.rel), arcname=e.rel, recursive=False)
    else:
        raise ValueError(f"formato desconocido: {f}")


# --- verificación ---------------------------------------------------------------

def _ruta_original(padre: str, entrada: Entrada) -> str:
    """Dónde está el original de una entrada. La ruta sale de lo que se listó al comprimir, nunca del
    nombre que trae el comprimido, y se comprueba que quede dentro de la carpeta (Zip Slip)."""
    base = os.path.realpath(padre)
    ruta = os.path.realpath(os.path.join(base, entrada.rel))
    if os.path.commonpath([base, ruta]) != base:
        raise RuntimeError(f"ruta fuera de la carpeta: {entrada.rel}")
    return ruta


def _sha256(ruta: str) -> str:
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(1024 * 1024), b""):
            util.punto_de_pausa()
            h.update(bloque)
    return h.hexdigest()


def verificar(archivo: str, padre: str, entradas: list[Entrada], formato: str) -> None:
    """Comprueba que el archivo contiene exactamente lo listado. Para tar compara el
    contenido byte a byte (sha256); para 7z y zip, su prueba interna (CRC) más nombres y tamaños."""
    esperados = {e.rel: e for e in entradas if e.tipo == "f"}
    vistos: dict[str, int] = {}
    if formato.startswith("tar"):
        proc = zf = None
        if formato == "tar.zst" and hay("zstd"):
            proc = subprocess.Popen([hay("zstd"), "-dc", "-q", "--long=27", archivo], stdout=subprocess.PIPE)
            t = tarfile.open(fileobj=proc.stdout, mode="r|")
        elif formato == "tar.zst":
            zf = _zstd_py.ZstdFile(archivo, "r")
            t = tarfile.open(fileobj=zf, mode="r|")
        else:
            t = tarfile.open(archivo, "r|*")
        try:
            for m in t:
                if not m.isfile():
                    continue
                f = t.extractfile(m)
                h = hashlib.sha256()
                for bloque in iter(lambda: f.read(1024 * 1024), b""):  # noqa: B023 (se usa en la misma vuelta)
                    util.punto_de_pausa()
                    h.update(bloque)
                if m.name in esperados and h.hexdigest() != _sha256(_ruta_original(padre, esperados[m.name])):
                    raise RuntimeError(f"contenido distinto en {m.name}")
                vistos[m.name] = m.size
        finally:
            t.close()
            if zf:
                zf.close()
            if proc:
                proc.stdout.close()
                if proc.wait() != 0:
                    raise RuntimeError("zstd no pudo leer el archivo")
    elif formato == "7z":
        r = util.correr([hay("7z"), "t", "-bd", archivo], capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(f"7z t falló: {r.stderr.strip() or r.stdout[-300:]}")
        r = util.correr([hay("7z"), "l", "-slt", "-ba", "-scsUTF-8", archivo], capture_output=True, text=True)
        ruta, tam, es_dir = None, 0, False
        for linea in r.stdout.splitlines() + [""]:
            if linea.startswith("Path = "):
                ruta = linea[7:]
            elif linea.startswith("Size = "):
                tam = int(linea[7:] or 0)
            elif linea.startswith("Attributes = "):
                attr = linea[13:].split()
                es_dir = bool(attr) and "D" in attr[0]
            elif not linea.strip() and ruta is not None:
                ruta = ruta.replace("\\", "/")  # 7z en Windows muestra "\\"
                if not es_dir and ruta in esperados:
                    vistos[ruta] = tam
                ruta, tam, es_dir = None, 0, False
    elif formato == "zip":
        with zipfile.ZipFile(archivo) as z:
            malo = z.testzip()
            if malo:
                raise RuntimeError(f"zip dañado en {malo}")
            for i in z.infolist():
                if not i.is_dir():
                    vistos[i.filename] = i.file_size
    faltan = set(esperados) - set(vistos)
    if faltan:
        raise RuntimeError(f"faltan {len(faltan)} archivos en el comprimido, ej.: {sorted(faltan)[0]}")
    for rel, e in esperados.items():
        if vistos[rel] != e.tam:
            raise RuntimeError(f"tamaño distinto en {rel}")


def _comprobar_que_no_pisa(nombres, en: str) -> None:
    for n in nombres:
        if os.path.lexists(os.path.join(en, n)) and not n.endswith("/"):
            raise FileExistsError(f"ya existe {n}")


def extraer(archivo: str, en: str) -> None:
    """Descomprime `archivo` dentro de la carpeta `en` sin pisar nada existente."""
    os.makedirs(en, exist_ok=True)
    n = os.path.basename(archivo)
    if n.endswith(".tar.zst") and plataforma.tar_gnu() and hay("zstd"):
        r = util.correr([plataforma.tar_gnu(), "--zstd", "--keep-old-files", "-xf", archivo, "-C", en])
        if r.returncode != 0:
            raise RuntimeError("tar no pudo extraer (¿ya existe la carpeta?)")
    elif n.endswith(".tar.zst"):
        if _zstd_py is None:
            raise RuntimeError("para abrir .tar.zst hace falta zstd o Python 3.14 o más nuevo "
                               "(en Windows 11 también lo abre el Explorador)")
        with _zstd_py.ZstdFile(archivo, "r") as z, tarfile.open(fileobj=z, mode="r|") as t:
            nombres = [m.name for m in t if not m.isdir()]
        _comprobar_que_no_pisa(nombres, en)
        with _zstd_py.ZstdFile(archivo, "r") as z, tarfile.open(fileobj=z, mode="r|") as t:
            t.extractall(en, filter="data")
    elif n.endswith(".7z"):
        r = util.correr([hay("7z") or "7z", "x", "-aos", "-bd", f"-o{en}", archivo], capture_output=True)
        if r.returncode != 0:
            raise RuntimeError("7z no pudo extraer")
    elif n.endswith(".zip"):
        with zipfile.ZipFile(archivo) as z:
            _comprobar_que_no_pisa([i.filename for i in z.infolist() if not i.is_dir()], en)
            z.extractall(en)
    elif n.endswith((".tar.xz", ".tar", ".tar.gz", ".tgz")):
        with tarfile.open(archivo) as t:
            _comprobar_que_no_pisa([m.name for m in t.getmembers() if not m.isdir()], en)
            t.extractall(en, filter="data")
    else:
        raise ValueError(f"no sé abrir {n}")
    registrar("extraido", f"{archivo} -> {en}")
