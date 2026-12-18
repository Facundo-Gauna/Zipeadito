"""Subida a Google Drive (o cualquier remoto) usando rclone."""
from __future__ import annotations

import os
import subprocess

from zipeadito.config import registrar
from zipeadito.util import correr_mostrando, es_terminal, hay, rojo


def _rclone() -> str:
    p = hay("rclone")
    if not p:
        raise RuntimeError("falta rclone, el programa que sube a Drive: instalalo desde Dependencias "
                           "(o `zipeadito dependencias --instalar`) y conectá tu cuenta")
    return p


def _progreso() -> list[str]:
    # En la terminal, barra de progreso; en la ventana, una línea cada 10 segundos.
    return ["--progress"] if es_terminal() else ["--stats=10s", "--stats-one-line", "--stats-log-level", "NOTICE"]


class Drive:
    def __init__(self, remoto: str, carpeta: str = "Zipeadito"):
        self.rclone = _rclone()
        remoto = remoto.rstrip(":")
        r = subprocess.run([self.rclone, "listremotes"], capture_output=True, text=True, timeout=60)
        disponibles = [x.rstrip(":") for x in r.stdout.split()]
        if remoto not in disponibles:
            raise RuntimeError(f"el remoto '{remoto}' no existe en rclone "
                               f"(tenés: {', '.join(disponibles) or 'ninguno'}). Conectalo desde la página Drive o con: rclone config")
        self.remoto = remoto
        self.carpeta = carpeta.strip("/")

    def destino(self, relativo: str = "") -> str:
        partes = [p for p in (self.carpeta, relativo.strip("/")) if p and p != "."]
        return f"{self.remoto}:" + "/".join(partes)

    def subir(self, archivo: str, relativo: str = "") -> str | None:
        """Sube un archivo y comprueba tamaño y hash. Devuelve la ruta remota, o None si falló.
        Si ya existe idéntico en Drive, rclone no lo vuelve a subir (no duplica espacio)."""
        remoto = self.destino(relativo) + "/" + os.path.basename(archivo)
        if correr_mostrando([self.rclone, "copyto", archivo, remoto, "--checksum", *_progreso()]) != 0:
            print(rojo(f"  falló la subida de {archivo}"))
            return None
        c = subprocess.run([self.rclone, "check", os.path.dirname(archivo) or ".", self.destino(relativo),
                            "--one-way", "--include", "/" + _escapar(os.path.basename(archivo))],
                           capture_output=True, text=True)
        if c.returncode != 0:
            print(rojo(f"  la copia en Drive no coincide con la local: {c.stderr.strip()[-300:]}"))
            return None
        registrar("subido", f"{archivo} -> {remoto}")
        return remoto

    def espacio(self) -> str:
        r = subprocess.run([self.rclone, "about", f"{self.remoto}:"], capture_output=True, text=True, timeout=120)
        return r.stdout.strip()


def _escapar(nombre: str) -> str:
    """Escapa comodines de los filtros de rclone."""
    return "".join("\\" + c if c in "*?[]{}\\" else c for c in nombre)


def bajar(remoto_archivo: str, carpeta_local: str) -> str:
    """Descarga un archivo de un remoto de rclone a `carpeta_local` y comprueba que llegó entero."""
    rclone = _rclone()
    os.makedirs(carpeta_local, exist_ok=True)
    nombre = remoto_archivo.rstrip("/").rsplit("/", 1)[-1].rsplit(":", 1)[-1]
    local = os.path.join(carpeta_local, nombre)
    if os.path.exists(local):
        raise FileExistsError(f"ya existe {local}")
    if correr_mostrando([rclone, "copyto", remoto_archivo, local, *_progreso()]) != 0 or not os.path.isfile(local):
        raise RuntimeError(f"no se pudo bajar {remoto_archivo}")
    carpeta_remota = remoto_archivo[: len(remoto_archivo) - len(nombre)].rstrip("/") or remoto_archivo.split(":")[0] + ":"
    c = subprocess.run([rclone, "check", carpeta_remota, carpeta_local, "--one-way",
                        "--include", "/" + _escapar(nombre)], capture_output=True, text=True)
    if c.returncode != 0:
        os.remove(local)
        raise RuntimeError(f"la descarga no coincide con Drive: {c.stderr.strip()[-300:]}")
    return local
