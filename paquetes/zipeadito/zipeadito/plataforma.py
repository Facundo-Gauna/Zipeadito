"""Lo que cambia entre Linux, Windows y macOS: carpetas, papelera, notificaciones y programas."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys

ES_WINDOWS = sys.platform == "win32"
ES_MAC = sys.platform == "darwin"
ES_LINUX = sys.platform.startswith("linux")
NOMBRE_SO = "Windows" if ES_WINDOWS else "macOS" if ES_MAC else "Linux"
# True cuando corre como app sin Python (armada con PyInstaller): ahí no hay pip ni scripts .py.
EMPAQUETADO = bool(getattr(sys, "frozen", False))
CASA = os.path.expanduser("~")


def _env(var: str, defecto: str) -> str:
    return os.environ.get(var) or defecto


NOMBRE_VIEJO = "compresor"  # así se llamaba antes; sus ajustes y su lista de comprimidos se copian una vez


def _con_lo_viejo(base: str, nombre: str = "zipeadito") -> str:
    """base/nombre. Si todavía no existe y hay una carpeta de cuando se llamaba «compresor», la copia
    (no la mueve: la vieja queda como estaba, por si acaso)."""
    nueva = os.path.join(base, nombre)
    vieja = os.path.join(base, NOMBRE_VIEJO)
    if not os.path.exists(nueva) and os.path.isdir(vieja):
        try:
            shutil.copytree(vieja, nueva, symlinks=True)
        except OSError:
            pass  # si no se puede copiar se arranca de cero; la carpeta vieja sigue intacta
    return nueva


def carpeta_config() -> str:
    if ES_WINDOWS:
        return _con_lo_viejo(_env("APPDATA", os.path.join(CASA, "AppData", "Roaming")))
    if ES_MAC:
        return _con_lo_viejo(os.path.join(CASA, "Library", "Application Support"))
    return _con_lo_viejo(_env("XDG_CONFIG_HOME", os.path.join(CASA, ".config")))


def carpeta_estado() -> str:
    if ES_WINDOWS:
        return _con_lo_viejo(_env("LOCALAPPDATA", os.path.join(CASA, "AppData", "Local")))
    if ES_MAC:
        return os.path.join(carpeta_config(), "estado")
    return _con_lo_viejo(_env("XDG_STATE_HOME", os.path.join(CASA, ".local", "state")))


def discos_por_defecto() -> list[str]:
    if ES_WINDOWS:
        return [_env("SYSTEMDRIVE", "C:") + "\\", "~"]
    return ["/", "~"]


def protegidas() -> set[str]:
    """Carpetas que nunca se borran enteras, aunque te equivoques de ruta."""
    if ES_WINDOWS:
        sistema = _env("SYSTEMDRIVE", "C:") + "\\"
        base = {sistema, os.path.join(sistema, "Windows"), os.path.join(sistema, "Users"),
                _env("ProgramFiles", os.path.join(sistema, "Program Files")),
                _env("ProgramFiles(x86)", os.path.join(sistema, "Program Files (x86)")),
                _env("ProgramData", os.path.join(sistema, "ProgramData"))}
        base |= {f"{l}:\\" for l in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"}  # la raíz de cualquier unidad
        return {os.path.normcase(os.path.normpath(p)) for p in base}
    base = {"/", "/home", "/usr", "/etc", "/boot", "/var", "/opt", "/bin", "/lib", "/root", "/sbin", "/srv"}
    if ES_MAC:
        base |= {"/System", "/Applications", "/Library", "/Users", "/Volumes", "/private"}
    return base


def intocables() -> list[str]:
    """Carpetas en las que no se borra nada, ni ellas ni lo que tienen adentro (protegidas() solo
    cuida la carpeta exacta). Incluye las claves de SSH y GPG de tu carpeta personal."""
    claves = [os.path.join(CASA, ".ssh"), os.path.join(CASA, ".gnupg")]
    if ES_WINDOWS:
        sistema = _env("SYSTEMDRIVE", "C:") + "\\"
        return claves + [os.path.join(sistema, "Windows"),
                         _env("ProgramFiles", os.path.join(sistema, "Program Files")),
                         _env("ProgramFiles(x86)", os.path.join(sistema, "Program Files (x86)"))]
    base = ["/usr", "/etc", "/boot", "/bin", "/sbin", "/lib", "/lib64", "/var/lib", "/proc", "/sys", "/dev"]
    if ES_MAC:
        base += ["/System", "/private/etc", "/private/var/db"]
    return claves + base


def carpetas_de_programas() -> list[str]:
    """Carpetas de tu carpeta personal que administran programas (además de las ocultas): borrar
    algo adentro puede romper el programa, así que se pide una confirmación extra."""
    if ES_WINDOWS:
        return [os.path.join(CASA, "AppData")]
    if ES_MAC:
        return [os.path.join(CASA, "Library"), os.path.join(CASA, "Applications")]
    return [os.path.join(CASA, "Android"), os.path.join(CASA, "snap")]


def carpetas_de_sistema() -> list[str]:
    """Carpetas que el escaneo no recorre: son del sistema o de programas, no proyectos tuyos
    (en Windows AppData no es oculta y en Mac ~/Library pesa mucho y no es tuya para tocar)."""
    if ES_WINDOWS:
        sistema = _env("SYSTEMDRIVE", "C:") + "\\"
        return [os.path.join(CASA, "AppData"), os.path.join(sistema, "Windows"),
                _env("ProgramFiles", os.path.join(sistema, "Program Files")),
                _env("ProgramFiles(x86)", os.path.join(sistema, "Program Files (x86)")),
                _env("ProgramData", os.path.join(sistema, "ProgramData"))]
    if ES_MAC:
        return [os.path.join(CASA, "Library"), "/System", "/Library", "/private", "/Applications"]
    # ~/Android: el SDK de Android Studio pesa gigas y no es tuyo para borrar a mano.
    return ["/proc", "/sys", "/dev", "/run", "/usr", "/boot", "/etc", "/var/lib", "/snap",
            os.path.join(CASA, "Android")]


def mismo_camino(a: str, b: str) -> bool:
    return os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))


def buscar_programa(nombre: str) -> str | None:
    """Como `which`, pero también mira donde suelen instalar winget (Windows) y Homebrew (Mac),
    así algo recién instalado se encuentra sin reabrir Zipeadito."""
    nombres = [nombre] + (["7zz", "7za"] if nombre == "7z" else [])
    for n in nombres:
        p = shutil.which(n)
        if p:
            return p
    extra = []
    if ES_WINDOWS:
        pf = [_env("ProgramFiles", r"C:\Program Files"), _env("ProgramFiles(x86)", r"C:\Program Files (x86)")]
        exe = nombre if nombre.lower().endswith(".exe") else nombre + ".exe"
        extra = [os.path.join(_env("LOCALAPPDATA", ""), "Microsoft", "WinGet", "Links", exe)]
        if nombre in ("7z", "7z.exe"):
            extra += [os.path.join(x, "7-Zip", "7z.exe") for x in pf]
        elif nombre == "git":
            extra += [os.path.join(x, "Git", "cmd", "git.exe") for x in pf]
        elif nombre == "ollama":
            extra += [os.path.join(_env("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama.exe")]
    elif ES_MAC:
        extra = [os.path.join(d, n) for n in nombres for d in ("/opt/homebrew/bin", "/usr/local/bin")]
    for e in extra:
        if os.path.isfile(e):
            return e
    return None


def tar_gnu() -> str | None:
    """GNU tar (Linux; en Mac `brew install gnu-tar` da gtar). El tar de Windows y Mac es otro."""
    for n in ("gtar", "tar"):
        p = shutil.which(n)
        if p:
            try:
                r = subprocess.run([p, "--version"], capture_output=True, text=True, timeout=10)
            except (OSError, subprocess.TimeoutExpired):
                continue
            if "GNU tar" in r.stdout:
                return p
    return None


def notificar(titulo: str, texto: str) -> bool:
    """Notificación de escritorio. Devuelve False si no se pudo mostrar."""
    from zipeadito.idiomas import traducir
    titulo, texto = traducir(titulo), traducir(texto)
    try:
        if ES_LINUX and shutil.which("notify-send"):
            return subprocess.run(["notify-send", "-a", "Zipeadito", "-i", "drive-harddisk", titulo, texto],
                                  timeout=15).returncode == 0
        if ES_MAC:
            esc = lambda s: s.replace("\\", "\\\\").replace('"', '\\"')  # noqa: E731
            return subprocess.run(["osascript", "-e", f'display notification "{esc(texto)}" '
                                   f'with title "{esc(titulo)}"'], timeout=15).returncode == 0
        if ES_WINDOWS:
            # Notificación nativa de Windows 10/11 sin instalar nada, usando el id de PowerShell.
            xml = lambda s: (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")  # noqa: E731
                             .replace("'", "''"))
            ps = (
                "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType=WindowsRuntime] | Out-Null;"
                "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType=WindowsRuntime] | Out-Null;"
                f"$x = New-Object Windows.Data.Xml.Dom.XmlDocument; $x.LoadXml('<toast><visual><binding template=\"ToastGeneric\">"
                f"<text>{xml(titulo)}</text><text>{xml(texto)}</text></binding></visual></toast>');"
                "$id = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe';"
                "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($id).Show("
                "[Windows.UI.Notifications.ToastNotification]::new($x))")
            return subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                                  timeout=30, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        pass
    return False


def _papelera_finder(ruta: str) -> bool:
    """macOS: le pide al Finder que lo mande a la papelera, así queda "Devolver" (Put Back)."""
    lit = os.path.abspath(ruta).replace("\\", "\\\\").replace('"', '\\"')
    try:
        r = subprocess.run(["osascript", "-e",
                            f'tell application "Finder" to delete (POSIX file "{lit}")'],
                           capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.returncode == 0 and not os.path.lexists(ruta)


def _papelera_nsfilemanager(ruta: str) -> bool:
    """macOS sin Finder (por ejemplo por SSH): usa NSFileManager trashItemAtURL, el mismo
    mecanismo del sistema, que también guarda de dónde vino."""
    try:
        import ctypes
        import ctypes.util
        objc = ctypes.cdll.LoadLibrary(ctypes.util.find_library("objc"))
        ctypes.cdll.LoadLibrary(ctypes.util.find_library("Foundation"))
        objc.objc_getClass.restype = ctypes.c_void_p
        objc.objc_getClass.argtypes = [ctypes.c_char_p]
        objc.sel_registerName.restype = ctypes.c_void_p
        objc.sel_registerName.argtypes = [ctypes.c_char_p]
        envio = objc.objc_msgSend

        def mensaje(obj, sel, *args, tipos=()):
            f = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, *tipos)(
                ctypes.cast(envio, ctypes.c_void_p).value)
            return f(obj, objc.sel_registerName(sel), *args)

        cadena = mensaje(objc.objc_getClass(b"NSString"), b"stringWithUTF8String:",
                         os.path.abspath(ruta).encode("utf-8"), tipos=(ctypes.c_char_p,))
        url = mensaje(objc.objc_getClass(b"NSURL"), b"fileURLWithPath:", cadena,
                      tipos=(ctypes.c_void_p,))
        fm = mensaje(objc.objc_getClass(b"NSFileManager"), b"defaultManager")
        f = ctypes.CFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                             ctypes.c_void_p, ctypes.c_void_p)(ctypes.cast(envio, ctypes.c_void_p).value)
        ok = f(fm, objc.sel_registerName(b"trashItemAtURL:resultingItemURL:error:"), url, None, None)
    except Exception:
        return False
    return bool(ok) and not os.path.lexists(ruta)


def a_papelera(ruta: str) -> str:
    """Manda a la papelera del sistema. Devuelve dónde quedó (o una descripción)."""
    if ES_MAC:
        # Primero los caminos del sistema, que permiten "Devolver" desde la papelera.
        if _papelera_finder(ruta) or _papelera_nsfilemanager(ruta):
            return "papelera"
    try:
        from send2trash import send2trash  # opcional: pip install Send2Trash
    except ImportError:
        send2trash = None
    if send2trash is not None and not ES_LINUX:
        send2trash(ruta)
        return "papelera"
    if ES_MAC:
        destino = os.path.join(CASA, ".Trash", os.path.basename(ruta.rstrip("/")))
        base, n = destino, 1
        while os.path.lexists(destino):
            n += 1
            destino = f"{base} {n}"
        shutil.move(ruta, destino)
        return destino
    if ES_WINDOWS:
        tipo = "DeleteDirectory" if os.path.isdir(ruta) else "DeleteFile"
        lit = ruta.replace("'", "''")
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                            "Add-Type -AssemblyName Microsoft.VisualBasic;"
                            f"[Microsoft.VisualBasic.FileIO.FileSystem]::{tipo}('{lit}','OnlyErrorDialogs','SendToRecycleBin')"],
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode != 0 or os.path.lexists(ruta):
            raise OSError(f"no pude mandar {ruta} a la Papelera de reciclaje")
        return "Papelera de reciclaje"
    raise NotImplementedError  # Linux: lo resuelve borrar.py con el estándar XDG


def habilitar_colores_windows() -> None:
    if ES_WINDOWS:
        os.system("")  # activa los códigos de color en la consola de Windows 10+
