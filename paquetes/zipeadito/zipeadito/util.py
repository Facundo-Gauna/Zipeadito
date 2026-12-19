"""Utilidades: tamaños, fechas, preguntas interactivas y colores."""
from __future__ import annotations

import os
import re
import shutil
import stat
import subprocess
import sys
import threading
import time

_COLOR = bool(getattr(sys.stdout, "isatty", lambda: False)()) and os.environ.get("NO_COLOR") is None
if _COLOR and sys.platform == "win32":
    os.system("")  # activa los colores en la consola de Windows 10+


def _c(code: str, txt: str) -> str:
    return f"\033[{code}m{txt}\033[0m" if _COLOR else txt


def negrita(t: str) -> str:
    return _c("1", t)


def verde(t: str) -> str:
    return _c("32", t)


def amarillo(t: str) -> str:
    return _c("33", t)


def rojo(t: str) -> str:
    return _c("31", t)


def gris(t: str) -> str:
    return _c("90", t)


def humano(n: float) -> str:
    """Bytes a texto legible (1.2 GB)."""
    for unidad in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024 or unidad == "TB":
            return f"{n:.0f} {unidad}" if unidad == "B" else f"{n:.1f} {unidad}"
        n /= 1024
    return f"{n:.1f} TB"


def _sin_espacios(s) -> str:
    """'500 M ' -> '500M'. Sacar los espacios antes evita expresiones regulares que retroceden."""
    return "".join(str(s).split())


_EDAD = re.compile(r"(\d+(?:\.\d+)?)([dswmay]?)")
_UNIDADES = {"": 1, "b": 1, "k": 1024, "kb": 1024, "m": 1024**2, "mb": 1024**2,
             "g": 1024**3, "gb": 1024**3, "t": 1024**4, "tb": 1024**4}


def parse_tamano(s: str) -> int:
    """'500M', '1.5G', '200mb' -> bytes."""
    m = re.fullmatch(r"(\d+(?:\.\d+)?)([a-zA-Z]{0,2})", _sin_espacios(s))
    if not m or m.group(2).lower() not in _UNIDADES:
        raise ValueError(f"tamaño no válido: {s!r} (ejemplos: 500M, 2G)")
    return int(float(m.group(1)) * _UNIDADES[m.group(2).lower()])


_DIAS = {"d": 1, "s": 7, "w": 7, "m": 30, "a": 365, "y": 365}


def parse_seleccion(texto: str, maximo: int) -> list[int]:
    """'1,3,5-7' -> [1, 3, 5, 6, 7]. Ignora lo que está fuera de 1..maximo y lo que no se entiende."""
    res: list[int] = []
    for parte in texto.replace(" ", "").split(","):
        a, sep, z = parte.partition("-")
        if not (a.isdigit() and (not sep or z.isdigit())):
            continue
        # Acotado a 1..maximo antes de recorrer: «1-99999999999» no debe colgar el programa.
        for n in range(max(1, int(a)), min(int(z or a), maximo) + 1):
            if n not in res:
                res.append(n)
    return res


def parse_edad(s: str) -> float:
    """'6m' (meses), '1a' (año), '30d', '2s' (semanas) -> segundos."""
    m = _EDAD.fullmatch(_sin_espacios(s).lower())
    if not m:
        raise ValueError(f"edad no válida: {s!r} (ejemplos: 30d, 6m, 1a)")
    return float(m.group(1)) * _DIAS[m.group(2) or "d"] * 86400


def edad_texto(s: str) -> str:
    """'6m' -> '6 meses', '1a' -> '1 año', '30d' -> '30 días' (para mostrar, no para calcular)."""
    m = _EDAD.fullmatch(_sin_espacios(s).lower())
    if not m:
        return str(s)
    n, u = m.group(1), m.group(2) or "d"
    nombres = {"d": ("día", "días"), "s": ("semana", "semanas"), "w": ("semana", "semanas"),
               "m": ("mes", "meses"), "a": ("año", "años"), "y": ("año", "años")}[u]
    return f"{n} {nombres[0] if float(n) == 1 else nombres[1]}"


def hace(ts: float | None) -> str:
    """Timestamp -> 'hace 3 meses'."""
    if not ts:
        return "desconocido"
    d = (time.time() - ts) / 86400
    if d < 1:
        return "hoy"
    if d < 2:
        return "ayer"
    if d < 30:
        return f"hace {int(d)} días"
    if d < 365:
        meses = int(d // 30)
        return "hace 1 mes" if meses == 1 else f"hace {meses} meses"
    anios = round(d / 365, 1)
    if anios == int(anios):
        return "hace 1 año" if anios == 1 else f"hace {int(anios)} años"
    return f"hace {anios:.1f} años".replace(".", ",")


def tamano_en_disco(st: os.stat_result) -> int:
    """Espacio real ocupado (bloques), no el tamaño aparente."""
    bloques = getattr(st, "st_blocks", None)  # Windows no lo tiene
    return bloques * 512 if bloques is not None else st.st_size

def estado(e: os.DirEntry) -> os.stat_result:
    """stat de una entrada sin seguir enlaces. En Windows, para carpetas pide el stat completo
    (el de os.scandir trae el disco en 0) y trata las uniones (junctions) como enlaces."""
    st = e.stat(follow_symlinks=False)
    if sys.platform == "win32" and stat.S_ISDIR(st.st_mode):
        if e.is_junction():
            raise OSError("unión de Windows: no se sigue")
        st = os.stat(e.path, follow_symlinks=False)
    return st


def dentro_de(ruta: str, carpeta: str) -> bool:
    """True si `ruta` es `carpeta` o está adentro (respeta mayúsculas según el sistema)."""
    r, c = os.path.normcase(os.path.normpath(ruta)), os.path.normcase(os.path.normpath(carpeta))
    return r == c or r.startswith(c.rstrip(os.sep) + os.sep)


def uso_disco(ruta: str) -> tuple[int, int, int]:
    """(usado, total, libre) del disco donde está `ruta`. Funciona en Linux, Windows y Mac."""
    u = shutil.disk_usage(ruta)
    return u.used, u.total, u.free


def es_terminal() -> bool:
    return bool(getattr(sys.stdout, "isatty", lambda: False)())


# --- pausa -------------------------------------------------------------------------------
# «Pausar» en la ventana: los trabajos de Python se frenan en los puntos de pausa y los programas
# que estén corriendo (tar, zstd, 7z, ffmpeg...) se suspenden de verdad hasta «Seguir».

_seguir = threading.Event()
_seguir.set()
_procesos: set = set()
_candado = threading.Lock()


def en_pausa() -> bool:
    return not _seguir.is_set()


def _suspender(proc, parar: bool) -> None:
    if proc.poll() is not None:
        return
    try:
        if sys.platform == "win32":
            import ctypes
            k32, ntdll = ctypes.windll.kernel32, ctypes.windll.ntdll
            k32.OpenProcess.restype = ctypes.c_void_p
            h = k32.OpenProcess(0x0800, False, proc.pid)  # PROCESS_SUSPEND_RESUME
            if h:
                try:
                    (ntdll.NtSuspendProcess if parar else ntdll.NtResumeProcess)(ctypes.c_void_p(h))
                finally:
                    k32.CloseHandle(ctypes.c_void_p(h))
        else:
            import signal
            os.kill(proc.pid, signal.SIGSTOP if parar else signal.SIGCONT)
    except (OSError, AttributeError):
        pass


def pausar() -> None:
    with _candado:
        _seguir.clear()
        for p in list(_procesos):
            _suspender(p, True)


def seguir() -> None:
    with _candado:
        for p in list(_procesos):
            _suspender(p, False)
        _seguir.set()


def matar_procesos() -> None:
    """Para «Cancelar»: corta los programas que estén corriendo (también si estaban en pausa)."""
    with _candado:
        for p in list(_procesos):
            try:
                p.kill()
            except OSError:
                pass


def punto_de_pausa() -> None:
    """Si el trabajo está en pausa, espera acá. Espera de a poco, así «Cancelar» sigue andando."""
    while not _seguir.wait(0.2):
        pass


def anotar_proceso(proc) -> None:
    with _candado:
        _procesos.add(proc)
        if not _seguir.is_set():
            _suspender(proc, True)


def soltar_proceso(proc) -> None:
    with _candado:
        _procesos.discard(proc)


def esperar_procesos(*procs) -> list[int]:
    """Espera a los programas de a poco, así «Cancelar» en la ventana los corta en el momento
    (un wait() sin tiempo no deja que Python reciba la orden hasta que el programa termina) y
    «Pausar» los suspende."""
    for p in procs:
        anotar_proceso(p)
    try:
        for p in procs:
            while True:
                try:
                    p.wait(timeout=0.3)
                    break
                except subprocess.TimeoutExpired:
                    continue
    except BaseException:
        for p in procs:
            p.kill()
            p.wait()
        raise
    finally:
        for p in procs:
            soltar_proceso(p)
    return [p.returncode for p in procs]


def correr(cmd: list[str], *, capture_output: bool = False, text: bool = False) -> subprocess.CompletedProcess:
    """Como subprocess.run, pero se puede pausar y cancelar desde la ventana."""
    tubo = subprocess.PIPE if capture_output else None
    proc = subprocess.Popen(cmd, stdout=tubo, stderr=tubo, stdin=subprocess.DEVNULL, text=text,
                            **({"errors": "replace"} if text else {}))
    anotar_proceso(proc)
    try:
        while True:
            try:
                out, err = proc.communicate(timeout=0.3)
                break
            except subprocess.TimeoutExpired:
                continue
    except BaseException:
        proc.kill()
        proc.wait()
        raise
    finally:
        soltar_proceso(proc)
    return subprocess.CompletedProcess(cmd, proc.returncode, out, err)


def correr_mostrando(cmd: list[str]) -> int:
    """Corre un programa y muestra su salida con print(), así también aparece en la ventana
    (la interfaz gráfica solo ve los print, no lo que un programa escribe directo en la consola)."""
    if es_terminal():
        return subprocess.run(cmd).returncode
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace",
                            stdin=subprocess.DEVNULL)
    anotar_proceso(proc)
    try:
        with proc.stdout:
            for linea in proc.stdout:
                linea = linea.rstrip()
                if linea:
                    print("  " + linea)
    except BaseException:  # Cancelar en la ventana: no dejar el programa corriendo solo
        proc.kill()
        proc.wait()
        raise
    finally:
        soltar_proceso(proc)
    return proc.wait()


def hay(programa: str) -> str | None:
    from zipeadito.plataforma import buscar_programa
    return buscar_programa(programa)


_ANSI = re.compile(r"\033\[[0-9;]*m")


def sin_colores(t: str) -> str:
    return _ANSI.sub("", t)


# La interfaz gráfica pone acá un objeto con si_no/opcion/texto que muestra ventanitas.
INTERFAZ = None


class Preguntas:
    """Centraliza las confirmaciones para poder simular o automatizar (o mostrarlas en la ventana)."""

    def __init__(self, simular: bool = False, asumir_si: bool = False):
        self.simular = simular
        self.asumir_si = asumir_si

    def si_no(self, texto: str, defecto: bool = False) -> bool:
        from . import idiomas
        texto = idiomas.traducir(texto)
        ingles = idiomas.ACTUAL == "en"
        si, no = ("yes", "no") if ingles else ("sí", "no")
        if self.asumir_si:
            print(f"{texto} [{si[0]}] ({idiomas.traducir('automático')})")
            return True
        if INTERFAZ is not None:
            r = bool(INTERFAZ.si_no(sin_colores(texto).strip(), defecto))
            print(f"{texto} → {si if r else no}")
            return r
        if ingles:
            sufijo = "[Y/n]" if defecto else "[y/N]"
        else:
            sufijo = "[S/n]" if defecto else "[s/N]"
        while True:
            try:
                r = input(f"{texto} {sufijo} ").strip().lower()
            except EOFError:
                print()
                return False
            if not r:
                return defecto
            if r in ("s", "si", "sí", "y", "yes"):
                return True
            if r in ("n", "no"):
                return False
            print("Respondé s o n.")

    def opcion(self, texto: str, opciones: dict[str, str], defecto: str) -> str:
        """opciones: {'b': 'borrar', 'm': 'mantener'} -> devuelve la tecla."""
        from . import idiomas
        texto = idiomas.traducir(texto)
        opciones = {k: idiomas.traducir(v) for k, v in opciones.items()}
        if INTERFAZ is not None:
            r = INTERFAZ.opcion(sin_colores(texto).strip(), opciones, defecto)
            r = r if r in opciones else defecto
            print(f"{texto} → {opciones[r]}")
            return r
        etiquetas = " / ".join(
            f"[{k.upper() if k == defecto else k}] {v}" for k, v in opciones.items())
        while True:
            try:
                r = input(f"{texto}\n  {etiquetas}: ").strip().lower()
            except EOFError:
                print()
                return defecto
            if not r:
                return defecto
            if r[:1] in opciones:
                return r[:1]
            print("Opción no válida.")

    def texto(self, pregunta: str, defecto: str = "") -> str:
        """Pide un texto corto (ej: un número). Enter o cancelar = defecto."""
        from . import idiomas
        pregunta = idiomas.traducir(pregunta)
        if INTERFAZ is not None:
            r = INTERFAZ.texto(sin_colores(pregunta).strip(), defecto)
            return defecto if r is None else str(r).strip()
        try:
            return input(f"{pregunta} ").strip() or defecto
        except EOFError:
            print()
            return defecto


def tamano_carpeta(ruta: str) -> int:
    """Espacio en disco de una carpeta (sin seguir enlaces). 0 si no existe."""
    total = 0
    pila = [ruta]
    while pila:
        actual = pila.pop()
        try:
            with os.scandir(actual) as it:
                for e in it:
                    try:
                        st = estado(e)
                    except OSError:
                        continue
                    if stat.S_ISDIR(st.st_mode):
                        pila.append(e.path)
                    else:
                        total += tamano_en_disco(st)
        except OSError:
            pass
    return total
