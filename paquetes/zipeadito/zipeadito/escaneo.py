"""Recorre carpetas sin modificar nada y arma el inventario."""
from __future__ import annotations

import os
import stat
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from zipeadito import plataforma, reglas
from zipeadito.util import dentro_de, estado, punto_de_pausa, tamano_en_disco

GIT_ACTIVIDAD = ("HEAD", "index", "FETCH_HEAD", "ORIG_HEAD")


@dataclass
class Medida:
    bytes: int = 0
    archivos: int = 0
    ultima_mod: float = 0.0
    ultimo_acceso: float = 0.0
    bytes_ya_comprimidos: int = 0

    def sumar(self, otra: "Medida") -> None:
        self.bytes += otra.bytes
        self.archivos += otra.archivos
        self.bytes_ya_comprimidos += otra.bytes_ya_comprimidos
        self.ultima_mod = max(self.ultima_mod, otra.ultima_mod)
        self.ultimo_acceso = max(self.ultimo_acceso, otra.ultimo_acceso)


@dataclass
class Dependencia:
    ruta: str
    regla: reglas.Regla
    medida: Medida
    proyecto: str | None = None


@dataclass
class Grande:
    ruta: str
    bytes: int
    mtime: float
    atime: float
    proyecto: str | None = None


@dataclass
class Proyecto:
    ruta: str
    tipos: list[str]
    total: Medida = field(default_factory=Medida)       # todo, incluidas dependencias
    propio: Medida = field(default_factory=Medida)      # sin dependencias ni .git
    dependencias: list[Dependencia] = field(default_factory=list)

    @property
    def nombre(self) -> str:
        return os.path.basename(self.ruta.rstrip("/\\")) or self.ruta

    @property
    def bytes_dependencias(self) -> int:
        return sum(d.medida.bytes for d in self.dependencias)

    @property
    def ultimo_uso(self) -> float:
        """Última modificación de su código o de git (no cuentan las dependencias)."""
        return self.propio.ultima_mod or self.total.ultima_mod


@dataclass
class Inventario:
    raiz: str
    proyectos: list[Proyecto] = field(default_factory=list)
    dependencias_sueltas: list[Dependencia] = field(default_factory=list)
    grandes: list[Grande] = field(default_factory=list)
    total: Medida = field(default_factory=Medida)
    errores: list[str] = field(default_factory=list)
    atime_confiable: bool = True
    segundos: float = 0.0

    def todas_las_dependencias(self) -> list[Dependencia]:
        deps = [d for p in self.proyectos for d in p.dependencias]
        return deps + self.dependencias_sueltas


def atime_confiable(ruta: str) -> bool:
    """False si el disco está montado con noatime (la fecha de último acceso no sirve).
    En Windows y Mac no lo puedo saber con certeza, así que no me fío."""
    if not sys.platform.startswith("linux"):
        return False
    try:
        with open("/proc/mounts", encoding="utf-8") as f:
            montajes = [linea.split() for linea in f]
    except OSError:
        return True
    ruta = os.path.realpath(ruta)
    mejor, opciones = "", ""
    for m in montajes:
        if len(m) >= 4 and (ruta == m[1] or ruta.startswith(m[1].rstrip("/") + "/")) and len(m[1]) >= len(mejor):
            mejor, opciones = m[1], m[3]
    return "noatime" not in opciones.split(",")


class Escaner:
    def __init__(self, umbral_grande: int = 500 * 1024**2, incluir_ocultas: bool = False,
                 excluir: list[str] | None = None, progreso: bool = True,
                 al_avanzar: Callable[[str, int, int], None] | None = None,
                 saltear_sistema: bool = True):
        """al_avanzar(carpeta, archivos, bytes) se llama cada tanto mientras recorre (para la ventana).
        saltear_sistema: no entra a AppData, ~/Library, /usr y parecidas (salvo que las pidas como raíz)."""
        self.umbral_grande = umbral_grande
        self.incluir_ocultas = incluir_ocultas
        self.excluir = [os.path.realpath(os.path.expanduser(e)) for e in (excluir or [])]
        self.sistema = [os.path.realpath(c) for c in plataforma.carpetas_de_sistema()] if saltear_sistema else []
        self.progreso = progreso and sys.stderr.isatty()
        self.al_avanzar = al_avanzar
        self._ult_progreso = 0.0
        self._dev = None
        self._archivos = 0
        self._bytes = 0
        self._vistos: set[tuple[int, int]] = set()  # (st_dev, st_ino) de archivos con enlaces duros
        self.inv: Inventario | None = None

    # -- helpers -------------------------------------------------------------
    def _avisar(self, ruta: str) -> None:
        if not (self.progreso or self.al_avanzar):
            return
        ahora = time.monotonic()
        if ahora - self._ult_progreso <= 0.2:
            return
        self._ult_progreso = ahora
        if self.al_avanzar is not None:
            self.al_avanzar(ruta, self._archivos, self._bytes)
        if self.progreso:
            txt = ruta if len(ruta) < 90 else "…" + ruta[-89:]
            sys.stderr.write(f"\r\033[Kescaneando {txt}")
            sys.stderr.flush()

    def _listar(self, ruta: str) -> list[os.DirEntry]:
        punto_de_pausa()
        try:
            with os.scandir(ruta) as it:
                return list(it)
        except OSError as e:
            self.inv.errores.append(f"{ruta}: {e.strerror}")
            return []

    def _repetido(self, st: os.stat_result) -> bool:
        """True si es otro nombre (enlace duro) de un archivo ya contado: ocupa el disco una sola vez,
        así que no se suma de nuevo ni aparece dos veces entre los grandes."""
        if st.st_nlink <= 1:
            return False
        clave = (st.st_dev, st.st_ino)
        if clave in self._vistos:
            return True
        self._vistos.add(clave)
        return False

    def _excluida(self, ruta: str) -> bool:
        if any(dentro_de(ruta, e) for e in self.excluir):
            return True
        # Las de sistema se saltean salvo que estés escaneando adentro de una (la pediste vos).
        return any(dentro_de(ruta, c) and not dentro_de(self.inv.raiz, c) for c in self.sistema)

    def medir(self, ruta: str) -> Medida:
        """Tamaño total de una carpeta (sin seguir enlaces ni cambiar de disco)."""
        m = Medida()
        pila = [ruta]
        while pila:
            actual = pila.pop()
            self._avisar(actual)
            for e in self._listar(actual):
                try:
                    st = estado(e)
                except OSError:
                    continue
                if stat.S_ISDIR(st.st_mode):
                    if st.st_dev == self._dev:
                        pila.append(e.path)
                elif stat.S_ISREG(st.st_mode):
                    if self._repetido(st):
                        continue
                    tam = tamano_en_disco(st)
                    self._archivos += 1
                    self._bytes += tam
                    m.bytes += tam
                    m.archivos += 1
                    m.ultima_mod = max(m.ultima_mod, st.st_mtime)
                    m.ultimo_acceso = max(m.ultimo_acceso, st.st_atime)
                    if reglas.ya_comprimido(e.name):
                        m.bytes_ya_comprimidos += tam
        return m

    # -- recorrido principal -------------------------------------------------
    def escanear(self, raiz: str) -> Inventario:
        raiz = os.path.realpath(os.path.expanduser(raiz))
        inicio = time.monotonic()
        self.inv = Inventario(raiz=raiz, atime_confiable=atime_confiable(raiz))
        self._dev = os.stat(raiz).st_dev
        self._archivos = self._bytes = 0
        self._vistos = set()
        self._recorrer(raiz, proyecto=None, medida_padre=self.inv.total)
        if self.progreso:
            sys.stderr.write("\r\033[K")
        self.inv.grandes.sort(key=lambda g: g.bytes, reverse=True)
        self.inv.proyectos.sort(key=lambda p: p.total.bytes, reverse=True)
        self.inv.segundos = time.monotonic() - inicio
        if self.al_avanzar is not None:
            self.al_avanzar(raiz, self._archivos, self._bytes)
        return self.inv

    def _recorrer(self, ruta: str, proyecto: Proyecto | None, medida_padre: Medida) -> None:
        self._avisar(ruta)
        entradas = self._listar(ruta)
        nombres = {e.name for e in entradas}

        if proyecto is None:
            tipos = reglas.tipos_de_proyecto(nombres)
            if tipos:
                proyecto = Proyecto(ruta=ruta, tipos=tipos)
                self.inv.proyectos.append(proyecto)
                medida_local = Medida()
                self._recorrer_entradas(ruta, entradas, nombres, proyecto, medida_local)
                proyecto.total = medida_local
                medida_padre.sumar(medida_local)
                return
        self._recorrer_entradas(ruta, entradas, nombres, proyecto, medida_padre)

    def _recorrer_entradas(self, ruta, entradas, nombres, proyecto, medida) -> None:
        for e in entradas:
            try:
                st = estado(e)
            except OSError as err:
                self.inv.errores.append(f"{e.path}: {err.strerror}")
                continue
            if stat.S_ISREG(st.st_mode):
                if self._repetido(st):
                    continue
                tam = tamano_en_disco(st)
                self._archivos += 1
                self._bytes += tam
                medida.bytes += tam
                medida.archivos += 1
                medida.ultima_mod = max(medida.ultima_mod, st.st_mtime)
                medida.ultimo_acceso = max(medida.ultimo_acceso, st.st_atime)
                if reglas.ya_comprimido(e.name):
                    medida.bytes_ya_comprimidos += tam
                if proyecto is not None:
                    proyecto.propio.bytes += tam
                    proyecto.propio.archivos += 1
                    proyecto.propio.ultima_mod = max(proyecto.propio.ultima_mod, st.st_mtime)
                if tam >= self.umbral_grande:
                    self.inv.grandes.append(Grande(e.path, tam, st.st_mtime, st.st_atime,
                                                   proyecto.ruta if proyecto else None))
                continue
            if not stat.S_ISDIR(st.st_mode) or st.st_dev != self._dev:
                continue  # enlaces, dispositivos y otros discos no se tocan
            if self._excluida(e.path):
                continue

            if e.name == ".git":
                m = self.medir(e.path)
                medida.sumar(m)
                if proyecto is not None:
                    for nombre in GIT_ACTIVIDAD:
                        try:
                            t = os.stat(os.path.join(e.path, nombre)).st_mtime
                            proyecto.propio.ultima_mod = max(proyecto.propio.ultima_mod, t)
                        except OSError:
                            pass
                continue
            if reglas.ignorar(e.name):
                continue

            regla = reglas.regla_para(e.name, ruta, nombres)
            if regla is not None:
                m = self.medir(e.path)
                medida.sumar(m)
                dep = Dependencia(e.path, regla, m, proyecto.ruta if proyecto else None)
                (proyecto.dependencias if proyecto else self.inv.dependencias_sueltas).append(dep)
                continue

            if proyecto is None and e.name.startswith(".") and not self.incluir_ocultas:
                continue
            self._recorrer(e.path, proyecto, medida)


def escanear(raiz: str, **kw) -> Inventario:
    return Escaner(**kw).escanear(raiz)
