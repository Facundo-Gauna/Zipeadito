# -*- mode: python ; coding: utf-8 -*-
# Arma Zipeadito como app que no necesita Python instalado.
#   Windows: dist/Zipeadito.exe (la ventana) y dist/zipeadito-cli.exe (la terminal)
#   macOS:   dist/Zipeadito.app
#   Linux:   dist/zipeadito (un solo archivo)
# Uso, desde la carpeta del repo:  pyinstaller empaquetar/zipeadito.spec
import os
import sys

from PyInstaller.utils.hooks import collect_submodules, copy_metadata

AQUI = os.path.abspath(SPECPATH)
RAIZ = os.path.dirname(AQUI)
with open(os.path.join(RAIZ, "VERSION"), encoding="utf-8") as f:
    VERSION = f.read().strip()
PAQUETES = [os.path.join(RAIZ, "paquetes", p) for p in ("zipeadito", "zipeadito-gui", "zipeadito-ia")]

ocultos = []
for mod in ("zipeadito", "zipeadito_gui", "zipeadito_ia", "keyring.backends", "PIL", "send2trash"):
    try:
        ocultos += collect_submodules(mod)
    except Exception:
        pass
datos = []
for dist in ("keyring", "anthropic"):
    try:
        datos += copy_metadata(dist)
    except Exception:
        pass

a = Analysis(
    [os.path.join(AQUI, "lanzador.py")],
    pathex=PAQUETES,
    hiddenimports=ocultos + ["anthropic", "tkinter", "tkinter.ttk"],
    datas=datos,
    excludes=["pytest", "IPython", "matplotlib", "numpy"],
    noarchive=False,
)
pyz = PYZ(a.pure)
icono = os.path.join(AQUI, "icono.png")

if sys.platform == "darwin":
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Zipeadito", console=False,
              icon=icono, argv_emulation=False)
    coll = COLLECT(exe, a.binaries, a.datas, name="Zipeadito")
    app = BUNDLE(coll, name="Zipeadito.app", icon=icono, bundle_identifier="io.github.facundo-gauna.zipeadito",
                 info_plist={"CFBundleShortVersionString": os.environ.get("ZIPEADITO_VERSION", VERSION),
                             "NSHighResolutionCapable": True,
                             "NSDesktopFolderUsageDescription": "Zipeadito revisa tus carpetas para liberar espacio.",
                             "NSDocumentsFolderUsageDescription": "Zipeadito revisa tus carpetas para liberar espacio.",
                             "NSDownloadsFolderUsageDescription": "Zipeadito revisa tus carpetas para liberar espacio."})
else:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [],
              name="Zipeadito" if sys.platform == "win32" else "zipeadito",
              console=sys.platform != "win32", icon=icono, upx=False)
    if sys.platform == "win32":
        # La app de Windows no tiene consola (si no, abriría una ventana negra), así que en la
        # terminal no mostraría nada. Para eso va un segundo programa, con consola, al lado.
        exe_terminal = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="zipeadito-cli",
                           console=True, icon=icono, upx=False)
