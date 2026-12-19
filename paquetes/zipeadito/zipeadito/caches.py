"""Cachés de herramientas y del sistema que se pueden vaciar sin perder trabajo."""
from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass, field

import sys

from zipeadito import borrar, idiomas, pacman, plataforma
from zipeadito.config import registrar
from zipeadito.util import Preguntas, correr_mostrando, es_terminal, gris, hay, humano, negrita, rojo, tamano_carpeta, verde

H = os.path.expanduser


@dataclass
class Cache:
    nombre: str
    rutas: list[str] = field(default_factory=list)    # para medir (y para vaciar si no hay comando)
    comando: list[str] = field(default_factory=list)  # forma oficial de limpiar, si existe
    programa: str = ""                    # solo se ofrece si este programa está instalado
    admin: bool = False                   # pide contraseña (sudo/pkexec)
    nota: str = ""
    vaciar_rutas: bool = False            # sin comando: borrar el contenido de `rutas`
    medir_con: list[str] = field(default_factory=list)  # comando que informa el tamaño
    donde: list[str] = field(default_factory=list)      # comando que dice dónde está la caché
    sistemas: tuple[str, ...] = ("Linux", "Windows", "macOS")
    tamano_conocido: int | None = None    # si ya se sabe cuánto ocupa, no se miden carpetas
    huerfanos: list[str] = field(default_factory=list)  # nombres al final de `comando`; se revisan antes de borrar

    def disponible(self) -> bool:
        if plataforma.NOMBRE_SO not in self.sistemas:
            return False
        if self.programa and not hay(self.programa):
            return False
        if self.donde:
            self.rutas = _preguntar_ruta(self.donde) or self.rutas
        return bool(self.comando) or (self.vaciar_rutas and any(os.path.isdir(r) for r in self.rutas))


def _preguntar_ruta(cmd: list[str]) -> list[str]:
    """Le pregunta a la herramienta dónde guarda su caché (así sirve igual en los tres sistemas)."""
    prog = hay(cmd[0])
    if not prog:
        return []
    try:
        r = subprocess.run([prog, *cmd[1:]], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return []
    linea = (r.stdout.strip().splitlines() or [""])[-1].strip()
    return [linea] if r.returncode == 0 and linea and os.path.isabs(linea) else []


def catalogo() -> list[Cache]:
    paccache = hay("paccache")
    L, W, M = ("Linux",), ("Windows",), ("macOS",)
    local = os.environ.get("LOCALAPPDATA", H("~/AppData/Local"))
    unidad = os.environ.get("SYSTEMDRIVE", "C:") + "\\"
    ps = ["powershell", "-NoProfile", "-NonInteractive", "-Command"]
    huerfanos = pacman.orfanos() if hay("pacman") and plataforma.NOMBRE_SO == "Linux" else []
    tam_huerfanos = sum(pacman.tamanos(huerfanos).values()) if huerfanos else None
    return [
        # --- Arch / Linux ---
        Cache("Paquetes descargados de pacman", ["/var/cache/pacman/pkg"],
              ["sudo", "paccache", "-rk1"] if paccache else ["sudo", "pacman", "-Sc", "--noconfirm"],
              "pacman", True,
              "deja la última versión de cada paquete instalado" if paccache
              else "borra los paquetes que ya no están instalados (instalá pacman-contrib para paccache)",
              medir_con=["paccache", "-dk1"] if paccache else [], sistemas=L),
        Cache("Paquetes de pacman ya desinstalados", ["/var/cache/pacman/pkg"],
              ["sudo", "paccache", "-ruk0"], "paccache", True, "solo paquetes que ya no tenés instalados",
              medir_con=["paccache", "-duk0"], sistemas=L),
        Cache("Compilaciones de AUR (yay)", [H("~/.cache/yay")], vaciar_rutas=True,
              nota="se vuelven a descargar al actualizar", sistemas=L),
        Cache("Compilaciones de AUR (paru)", [H("~/.cache/paru/clone")], vaciar_rutas=True,
              nota="se vuelven a descargar al actualizar", sistemas=L),
        *([Cache("Paquetes huérfanos (dependencias que nadie usa)", [],
                 ["sudo", "pacman", "-Rns", "--noconfirm", *huerfanos], "pacman", True,
                 "se desinstalan: " + ", ".join(huerfanos), tamano_conocido=tam_huerfanos,
                 huerfanos=list(huerfanos), sistemas=L)]
          if huerfanos else []),
        Cache("Registros del sistema (journal) por encima de 200 MB", [],
              ["sudo", "journalctl", "--vacuum-size=200M"], "journalctl", True,
              medir_con=["journalctl", "--disk-usage"], sistemas=L),
        Cache("Miniaturas de imágenes", [H("~/.cache/thumbnails")], vaciar_rutas=True,
              nota="se regeneran solas", sistemas=L),
        Cache("Volcados de memoria (coredumps)", ["/var/lib/systemd/coredump"],
              ["sudo", "find", "/var/lib/systemd/coredump", "-mindepth", "1", "-delete"], "find", True,
              "restos de programas que se cerraron mal", sistemas=L),
        Cache("Cachés de shaders (juegos y gráficos)",
              [H("~/.cache/mesa_shader_cache"), H("~/.cache/nvidia"), H("~/.cache/radv_builtin_shaders"),
               H("~/.cache/AMD")], vaciar_rutas=True,
              nota="se regeneran solas; el primer arranque de un juego puede tardar más", sistemas=L),
        Cache("Cachés de navegadores",
              [H("~/.cache/mozilla"), H("~/.cache/google-chrome"), H("~/.cache/chromium"),
               H("~/.cache/BraveSoftware"), H("~/.cache/qutebrowser")], vaciar_rutas=True,
              nota="cerrá el navegador antes; no toca tus perfiles ni contraseñas", sistemas=L),
        Cache("Caché de JetBrains (IDEs)", [H("~/.cache/JetBrains")], vaciar_rutas=True,
              nota="índices; se reconstruyen al abrir los proyectos", sistemas=L),
        Cache("Caché de wine y winetricks", [H("~/.cache/wine"), H("~/.cache/winetricks")], vaciar_rutas=True,
              nota="instaladores descargados; se vuelven a bajar", sistemas=L),
        Cache("Modelos de HuggingFace",
              [H("~/.cache/huggingface/hub"), H("~/.cache/huggingface/datasets"), H("~/.cache/huggingface/xet")],
              vaciar_rutas=True,
              nota="son modelos de IA: pueden ser gigas y se vuelven a bajar al usarlos", sistemas=L),
        Cache("Caché de pub (Dart/Flutter)", [H("~/.pub-cache/hosted"), H("~/.pub-cache/git")], vaciar_rutas=True,
              nota="se vuelve a bajar al compilar", sistemas=L),
        Cache("Papelera", [H("~/.local/share/Trash/files"), H("~/.local/share/Trash/info")],
              vaciar_rutas=True, nota="lo que está en la papelera se pierde para siempre", sistemas=L),
        Cache("Flatpak (runtimes sin usar)", [], ["flatpak", "uninstall", "--unused", "-y"], "flatpak",
              sistemas=L),
        # --- Windows ---
        Cache("Archivos temporales de Windows (%TEMP%)", [os.environ.get("TEMP", os.path.join(local, "Temp"))],
              vaciar_rutas=True, nota="los que estén en uso se saltean", sistemas=W),
        Cache("Papelera de reciclaje", [os.path.join(unidad, "$Recycle.Bin")],
              [*ps, "Clear-RecycleBin -Force -ErrorAction SilentlyContinue"], "powershell",
              nota="lo que está en la papelera se pierde para siempre", sistemas=W),
        # --- macOS ---
        Cache("Homebrew (descargas viejas)", [H("~/Library/Caches/Homebrew")], ["brew", "cleanup", "-s"], "brew",
              sistemas=M),
        Cache("Xcode DerivedData", [H("~/Library/Developer/Xcode/DerivedData")], vaciar_rutas=True,
              nota="Xcode lo vuelve a generar al compilar", sistemas=M),
        Cache("Simuladores de iOS que ya no sirven", [], ["xcrun", "simctl", "delete", "unavailable"], "xcrun",
              sistemas=M),
        Cache("CocoaPods", [H("~/Library/Caches/CocoaPods")], ["pod", "cache", "clean", "--all"], "pod",
              sistemas=M),
        Cache("Papelera", [H("~/.Trash")], vaciar_rutas=True,
              nota="lo que está en la papelera se pierde para siempre", sistemas=M),
        # --- en los tres ---
        Cache("npm", [H("~/.npm/_cacache"), os.path.join(local, "npm-cache")], ["npm", "cache", "clean", "--force"],
              "npm", donde=["npm", "config", "get", "cache"]),
        Cache("pnpm (paquetes que ningún proyecto usa)", [], ["pnpm", "store", "prune"], "pnpm",
              donde=["pnpm", "store", "path"]),
        Cache("yarn", [], ["yarn", "cache", "clean"], "yarn", donde=["yarn", "cache", "dir"]),
        Cache("pip", [], ["pip", "cache", "purge"], "pip", donde=["pip", "cache", "dir"]),
        Cache("uv", [], ["uv", "cache", "clean"], "uv", donde=["uv", "cache", "dir"]),
        Cache("Cargo (descargas de crates)", [H("~/.cargo/registry/cache"), H("~/.cargo/registry/src"),
                                              H("~/.cargo/git/checkouts")], vaciar_rutas=True,
              nota="se vuelven a bajar al compilar"),
        Cache("Go (módulos)", [], ["go", "clean", "-modcache"], "go", donde=["go", "env", "GOMODCACHE"]),
        Cache("Go (compilación)", [], ["go", "clean", "-cache"], "go", donde=["go", "env", "GOCACHE"]),
        Cache("Gradle", [H("~/.gradle/caches")], vaciar_rutas=True, nota="se vuelve a bajar al compilar"),
        Cache("Maven", [H("~/.m2/repository")], vaciar_rutas=True, nota="se vuelve a bajar al compilar"),
        Cache("Docker (contenedores parados, imágenes sin usar y caché de build)", [],
              ["docker", "system", "prune", "-f"], "docker",
              nota="no toca contenedores en marcha ni imágenes en uso; los volúmenes quedan",
              medir_con=["docker", "system", "df"]),
    ]


def medir(c: Cache) -> tuple[int, str]:
    """(bytes, texto). Si no hay nada que limpiar o el programa no responde, (0, "")."""
    if c.tamano_conocido is not None:
        return c.tamano_conocido, ""
    if c.medir_con:
        if not hay(c.medir_con[0]):
            return 0, ""
        try:
            r = subprocess.run([hay(c.medir_con[0]), *c.medir_con[1:]], capture_output=True, text=True, timeout=60)
        except subprocess.TimeoutExpired:
            return 0, ""
        if r.returncode != 0:        # ej: Docker instalado pero apagado
            return 0, ""
        texto = r.stdout.strip()
        if c.medir_con[0] == "paccache":  # simulación: «disk space saved: 4.14 GiB»
            m = re.search(r"disk space saved:\s*([\d.]+)\s*([KMGT]?)i?B", texto)
            return (int(float(m.group(1)) * 1024 ** "_KMGT".index(m.group(2) or "_")), "") if m else (0, "")
        m = re.search(r"take up ([\d.]+)\s*([KMGT]?)", texto)   # journalctl --disk-usage
        if m:
            tam = int(float(m.group(1)) * 1024 ** "_KMGT".index(m.group(2) or "_"))
            sobra = tam - 200 * 1024 * 1024
            return (sobra, "") if sobra > 0 else (0, "")
        return 0, texto
    return sum(tamano_carpeta(r) for r in c.rutas), ""


def _vaciar(c: Cache) -> int:
    """Borra el contenido (no la carpeta). Devuelve cuántas cosas no se pudieron borrar (en uso, permisos)."""
    fallos = 0
    for r in c.rutas:
        if not os.path.isdir(r):
            continue
        for e in os.scandir(r):
            try:
                borrar.borrar_definitivo(e.path)
            except OSError:
                fallos += 1
    return fallos


def comando_real(c: Cache) -> list[str] | None:
    """El comando listo para correr: ruta completa del programa y, si pide contraseña sin terminal,
    pkexec (ventanita gráfica) en lugar de sudo. None si así no se puede."""
    cmd = list(c.comando)
    if cmd and cmd[0] == "sudo":
        # En la ventana (o sin terminal) no hay dónde escribir la contraseña de sudo: pkexec la pide aparte.
        if not (es_terminal() and getattr(sys.stdin, "isatty", lambda: False)()):
            if not hay("pkexec"):
                return None
            cmd[0] = "pkexec"
        cmd = [cmd[0], hay(cmd[1]) or cmd[1], *cmd[2:]]
    elif cmd:
        cmd[0] = hay(cmd[0]) or cmd[0]
    return cmd


def encontrar() -> list[tuple[Cache, int, str]]:
    """Las cachés de esta compu que vale la pena mirar: (caché, bytes, texto del programa)."""
    items = []
    for c in catalogo():
        if not c.disponible():
            continue
        tam, texto = medir(c)
        if not texto and tam < 1024 * 1024:  # menos de 1 MB no vale la pena
            continue
        items.append((c, tam, texto))
    items.sort(key=lambda x: -x[1])
    return items


def limpiar(c: Cache, tam: int = 0) -> int:
    """Vacía una caché (ya confirmada). Devuelve los bytes liberados; lanza OSError si no se pudo."""
    if c.comando:
        if c.huerfanos:
            # La lista se armó hace rato: borrar solo lo que sigue siendo huérfano ahora.
            ahora = set(pacman.orfanos())
            quedan = [n for n in c.huerfanos if n in ahora]
            if not quedan:
                print(gris(idiomas.traducir("Ya no quedan huérfanos para desinstalar.")))
                return 0
            c = Cache(**{**c.__dict__, "comando": c.comando[:len(c.comando) - len(c.huerfanos)] + quedan,
                         "huerfanos": quedan})
        cmd = comando_real(c)
        if cmd is None:
            raise OSError(f"necesita tu contraseña: corrélo en una terminal: {' '.join(c.comando)}")
        codigo = correr_mostrando(cmd)
        if codigo != 0:
            raise OSError(f"el comando terminó con error ({codigo})")
        registrar("cache", " ".join(cmd))
    else:
        fallos = _vaciar(c)
        if fallos:
            print(gris(f"  {fallos} cosas estaban en uso o sin permiso; las dejé"))
    despues = sum(tamano_carpeta(r) for r in c.rutas)
    return max(0, tam - despues) if tam else 0


def revisar(preg: Preguntas, solo_medir: bool = False) -> int:
    items = encontrar()
    if not items:
        print(verde("No encontré cachés para limpiar."))
        return 0
    total = sum(t for _, t, _ in items)
    print(negrita(f"Cachés encontradas: {humano(total)}" + (" (más lo que informa Docker)" if any(t for _, _, t in items) else "")))
    for c, tam, texto in items:
        print(f"  {humano(tam) if tam else '':>9}  {idiomas.traducir(c.nombre)}"
              + (gris(idiomas.traducir("  (pide tu contraseña)")) if c.admin else ""))
        if c.nota:
            print(gris(f"             {idiomas.traducir(c.nota)}"))
        if texto:
            print(gris("             " + texto.replace("\n", "\n             ")))
    if preg.simular or solo_medir:
        return 0
    liberado = 0
    for c, tam, _ in items:
        como = " ".join(c.comando) if c.comando else "borrar su contenido"
        if not preg.si_no(f"\n¿Limpiar {c.nombre}? ({como})"):
            continue
        try:
            hecho = limpiar(c, tam)
            liberado += hecho
            print(verde(f"  listo{f', liberado {humano(hecho)}' if tam else ''}"))
        except OSError as e:
            print(rojo(f"  error: {e}"))
    if liberado:
        print(negrita(verde(f"\nLiberado: {humano(liberado)}")))
    return liberado
