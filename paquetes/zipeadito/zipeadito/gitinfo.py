"""Detecta trabajo de git que todavía no está a salvo en otro lado."""
from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass, field

from zipeadito.util import hay


@dataclass
class EstadoGit:
    sin_commitear: int = 0                                   # archivos modificados o nuevos
    sin_pushear: dict[str, int] = field(default_factory=dict)  # rama -> commits por delante
    sin_remoto: list[str] = field(default_factory=list)      # ramas locales sin upstream
    stashes: int = 0
    tiene_remoto: bool = False
    error: str = ""

    @property
    def limpio(self) -> bool:
        return not (self.sin_commitear or self.sin_pushear or self.sin_remoto or self.stashes or self.error)

    def resumen(self) -> str:
        partes = []
        if self.error:
            partes.append(f"no pude revisar git ({self.error})")
        if self.sin_commitear:
            partes.append(f"{self.sin_commitear} archivo(s) sin commitear")
        for rama, n in self.sin_pushear.items():
            partes.append(f"{n} commit(s) sin pushear en {rama}")
        if self.sin_remoto:
            if self.tiene_remoto:
                partes.append(f"rama(s) que nunca se subieron: {', '.join(self.sin_remoto)}")
            else:
                partes.append("el repo no tiene remoto (solo existe en esta compu)")
        if self.stashes:
            partes.append(f"{self.stashes} stash(es) guardados")
        return "; ".join(partes)


def _git(ruta: str, *args: str) -> str:
    r = subprocess.run(["git", "--no-optional-locks", "-C", ruta, *args], capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip().splitlines()[-1] if r.stderr.strip() else "error de git")
    return r.stdout


def revisar(ruta: str) -> EstadoGit | None:
    """None si la carpeta no es un repo de git."""
    if not os.path.isdir(os.path.join(ruta, ".git")) or not hay("git"):
        return None
    e = EstadoGit()
    try:
        e.sin_commitear = len([l for l in _git(ruta, "status", "--porcelain", "--untracked-files=normal").splitlines() if l])
        e.tiene_remoto = bool(_git(ruta, "remote").strip())
        for linea in _git(ruta, "for-each-ref", "--format=%(refname:short)\t%(upstream:short)",
                          "refs/heads").splitlines():
            rama, _, upstream = linea.partition("\t")
            if not upstream:
                e.sin_remoto.append(rama)
                continue
            try:
                n = int(_git(ruta, "rev-list", "--count", f"{upstream}..{rama}").strip() or 0)
            except RuntimeError:
                n = 0
            if n:
                e.sin_pushear[rama] = n
        e.stashes = len([l for l in _git(ruta, "stash", "list").splitlines() if l])
    except (RuntimeError, subprocess.TimeoutExpired) as err:
        e.error = str(err)
    return e
