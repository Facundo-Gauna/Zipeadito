"""Configuración en ~/.config/zipeadito/config.toml y registro de acciones."""
from __future__ import annotations

import os
import re
import shutil
import time
import tomllib

from zipeadito import plataforma

RUTA_CONFIG = os.path.join(plataforma.carpeta_config(), "config.toml")
RUTA_REGISTRO = os.path.join(plataforma.carpeta_estado(), "registro.log")

DEFECTOS = {
    "sin_uso": "6m",            # un proyecto sin cambios hace más de esto se considera inactivo
    "grande": "500M",           # desde qué tamaño un archivo es "grande"
    "formato": "auto",          # auto | tar.zst | 7z | zip | tar.xz | tar
    "nivel": "alto",            # rapido | normal | alto | maximo
    "excluir": [],              # rutas que nunca se tocan
    "incluir_ocultas": False,
    "idioma": "auto",           # auto (el del sistema) | es | en
    "drive": {"remoto": "", "carpeta": "Zipeadito"},
    "medios": {"lado_maximo": 2560, "calidad_jpeg": 85, "crf_video": 28, "codec_video": "libx265"},
    "ia": {"proveedor": "ninguno", "modelo": "", "enviar_contenido": False,
           "url_ollama": "http://localhost:11434", "comando": ""},
    "vigilar": {"tope": 80, "rutas": plataforma.discos_por_defecto(), "cada_horas": 6,
                "ofrecer_comprimir": True, "buscar_en": "~"},
}

PLANTILLA = """# Configuración de Zipeadito. Todo es opcional.
sin_uso = "6m"        # 30d, 6m, 1a ...
grande = "500M"
formato = "auto"      # auto | tar.zst | 7z | zip | tar.xz | tar
nivel = "alto"        # rapido | normal | alto | maximo
excluir = []          # ej: ["~/Facundo/no-tocar"]
idioma = "auto"       # auto (el del sistema) | es | en

[drive]
remoto = ""           # nombre del remoto de rclone, ej: "gdrive"
carpeta = "Zipeadito" # carpeta dentro de Drive

[medios]
lado_maximo = 2560    # px del lado más largo al achicar imágenes
calidad_jpeg = 85
crf_video = 28        # más alto = más chico y menos calidad
codec_video = "libx265"

[ia]
proveedor = "ninguno" # ninguno | anthropic | ollama | comando
modelo = ""           # vacío = el de cada proveedor por defecto
enviar_contenido = false  # true = manda también el comienzo de README/código

[vigilar]
tope = 80             # % de uso del disco a partir del cual avisa
rutas = RUTAS_DEFECTO  # discos a revisar (si son el mismo, se cuenta una vez)
cada_horas = 6        # cada cuánto revisa el temporizador (zipeadito vigilar --instalar)
ofrecer_comprimir = true  # al pasar el tope, ofrecer comprimir proyectos sin uso (siempre pregunta antes)
buscar_en = "~"      # dónde buscar esos proyectos
"""


PLANTILLA = PLANTILLA.replace("RUTAS_DEFECTO", "[" + ", ".join(
    '"' + r.replace("\\", "\\\\") + '"' for r in plataforma.discos_por_defecto()) + "]")


def _fusionar(base: dict, extra: dict) -> dict:
    out = dict(base)
    for k, v in extra.items():
        out[k] = _fusionar(base[k], v) if isinstance(v, dict) and isinstance(base.get(k), dict) else v
    return out


def cargar(ruta: str | None = None) -> dict:
    ruta = ruta or RUTA_CONFIG
    if not os.path.exists(ruta):
        return _fusionar(DEFECTOS, {})
    with open(ruta, "rb") as f:
        return _fusionar(DEFECTOS, tomllib.load(f))


def crear_plantilla(ruta: str | None = None) -> str:
    ruta = ruta or RUTA_CONFIG
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    if not os.path.exists(ruta):
        with open(ruta, "w", encoding="utf-8") as f:
            f.write(PLANTILLA)
    return ruta


def _toml(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, str):
        return '"' + v.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(_toml(x) for x in v) + "]"
    raise TypeError(f"no sé guardar {type(v).__name__} en la configuración")


def _fin_valor(lineas: list[str], i: int, desde: int) -> tuple[int, str]:
    """Busca dónde termina el valor que empieza en lineas[i][desde:]. Devuelve el índice de la
    última línea del valor y el comentario que la sigue (con su espacio), si hay."""
    nivel, comillas = 0, None
    j = i
    while j < len(lineas):
        linea = lineas[j]
        k = desde if j == i else 0
        while k < len(linea):
            c = linea[k]
            if comillas:
                if c == "\\" and comillas == '"':
                    k += 2
                    continue
                if c == comillas:
                    comillas = None
            elif c in "\"'":
                comillas = c
            elif c in "[{":
                nivel += 1
            elif c in "]}":
                nivel -= 1
            elif c == "#":
                if nivel <= 0:
                    resto = linea[:k]
                    return j, linea[len(resto.rstrip()):]
                break  # comentario dentro de una lista de varias líneas
            k += 1
        if nivel <= 0 and not comillas:
            return j, ""
        j += 1
    raise ValueError("valor sin cerrar")


def _con_comentarios(cfg: dict, texto: str) -> str:
    """Reemplaza los valores dentro del texto existente, conservando comentarios y orden.
    Las claves o tablas que no estaban se agregan al final de su tabla o del archivo."""
    lineas = texto.splitlines()
    tabla = None
    vistas: dict = {}
    fin_tabla: dict = {None: -1}
    i = 0
    salida: list[str] = []
    patron_tabla = re.compile(r"^\s*\[([A-Za-z0-9_\-]+)\]\s*(#.*)?$")
    patron_clave = re.compile(r"^(\s*)([A-Za-z0-9_\-]+)(\s*=\s*)")
    while i < len(lineas):
        linea = lineas[i]
        m = patron_tabla.match(linea)
        if m:
            tabla = m.group(1)
            if tabla in vistas:
                raise ValueError("tabla repetida")
            vistas[tabla] = set()
            salida.append(linea)
            fin_tabla[tabla] = len(salida) - 1
            i += 1
            continue
        if linea.lstrip().startswith("["):
            raise ValueError("encabezado que no entiendo")
        m = patron_clave.match(linea)
        if m:
            clave = m.group(2)
            destino = cfg if tabla is None else cfg.get(tabla)
            fin, comentario = _fin_valor(lineas, i, m.end())
            vistas.setdefault(tabla, set()).add(clave)
            if isinstance(destino, dict) and clave in destino and not isinstance(destino[clave], dict):
                salida.append(m.group(1) + clave + m.group(3) + _toml(destino[clave]) + comentario)
            else:
                salida.extend(lineas[i:fin + 1])  # algo que la interfaz no maneja: queda igual
            fin_tabla[tabla] = len(salida) - 1
            i = fin + 1
            continue
        salida.append(linea)
        i += 1
    # Claves nuevas: al final de su tabla (de atrás para adelante para no correr índices).
    agregados = []
    for nombre, valor in cfg.items():
        if isinstance(valor, dict):
            if nombre not in vistas:
                continue
            faltan = [f"{k} = {_toml(v)}" for k, v in valor.items() if k not in vistas[nombre]]
        else:
            if nombre in vistas.get(None, set()):
                continue
            faltan = [f"{nombre} = {_toml(valor)}"]
            nombre = None
        if faltan:
            pos = fin_tabla.get(nombre, -1)
            if nombre is None and pos == -1:  # sin claves sueltas: antes de la primera tabla
                cabeceras = [n for n, x in enumerate(salida) if patron_tabla.match(x)]
                pos = cabeceras[0] - 1 if cabeceras else len(salida) - 1
                while pos >= 0 and not salida[pos].strip():
                    pos -= 1
            agregados.append((pos, faltan))
    por_lugar: dict[int, list[str]] = {}
    for pos, faltan in agregados:
        por_lugar.setdefault(pos, []).extend(faltan)
    for pos in sorted(por_lugar, reverse=True):
        salida[pos + 1:pos + 1] = por_lugar[pos]
    for nombre, valor in cfg.items():
        if isinstance(valor, dict) and nombre not in vistas:
            salida += ["", f"[{nombre}]"] + [f"{k} = {_toml(v)}" for k, v in valor.items()]
    return "\n".join(salida) + "\n"


def _regenerar(cfg: dict) -> str:
    lineas = ["# Configuración de Zipeadito (guardada desde la interfaz).", ""]
    tablas = []
    for k, v in cfg.items():
        if isinstance(v, dict):
            tablas.append((k, v))
        else:
            lineas.append(f"{k} = {_toml(v)}")
    for nombre, tabla in tablas:
        lineas += ["", f"[{nombre}]"] + [f"{k} = {_toml(v)}" for k, v in tabla.items()]
    return "\n".join(lineas) + "\n"


def _coincide(cfg: dict, leido: dict) -> bool:
    for k, v in cfg.items():
        if isinstance(v, dict):
            if not isinstance(leido.get(k), dict) or not _coincide(v, leido[k]):
                return False
        elif leido.get(k) != (list(v) if isinstance(v, tuple) else v):
            return False
    return True


def guardar(cfg: dict, ruta: str | None = None) -> str:
    """Guarda la configuración (lo usa la interfaz gráfica). Conserva los comentarios y el orden
    del archivo que ya existe (o de la plantilla). Deja una copia del archivo anterior en
    config.toml.bak. Nunca guarda claves: esas van al llavero (ver claves.py)."""
    ruta = ruta or RUTA_CONFIG
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    base = PLANTILLA
    if os.path.exists(ruta):
        try:
            with open(ruta, encoding="utf-8") as f:
                base = f.read()
        except (OSError, UnicodeDecodeError):
            base = PLANTILLA
    texto = None
    try:
        candidato = _con_comentarios(cfg, base)
        if _coincide(cfg, tomllib.loads(candidato)):
            texto = candidato
    except (ValueError, tomllib.TOMLDecodeError):
        texto = None
    if texto is None:
        texto = _regenerar(cfg)
    tomllib.loads(texto)  # si algo quedó mal, mejor fallar antes de tocar el archivo
    if os.path.exists(ruta):
        shutil.copy2(ruta, ruta + ".bak")
    tmp = ruta + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(texto)
    os.replace(tmp, ruta)
    return ruta


def registrar(accion: str, detalle: str, *extra: str) -> None:
    """Deja constancia de cada cambio real en disco: fecha, acción, detalle y columnas extra
    (los borrados agregan tamaño en bytes y destino), separados por tabulador."""
    columnas = [time.strftime('%Y-%m-%d %H:%M:%S'), accion, detalle, *extra]
    try:
        os.makedirs(os.path.dirname(RUTA_REGISTRO), exist_ok=True)
        with open(RUTA_REGISTRO, "a", encoding="utf-8") as f:
            f.write("\t".join(c.replace("\t", " ").replace("\n", " ") for c in columnas) + "\n")
    except OSError:
        pass


def leer_registro() -> list[list[str]]:
    """Las líneas del registro, cada una partida en columnas (las viejas tienen 3, los borrados 5)."""
    try:
        with open(RUTA_REGISTRO, encoding="utf-8", errors="replace") as f:
            return [linea.rstrip("\n").split("\t") for linea in f if linea.strip()]
    except OSError:
        return []
