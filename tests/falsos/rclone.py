"""Un rclone de mentira para las pruebas: el remoto «falso:» es la carpeta de RCLONE_FALSO_RAIZ.
Entiende listremotes, copyto, check y about, que es lo que usa Zipeadito."""
import hashlib
import os
import shutil
import sys

RAIZ = os.environ["RCLONE_FALSO_RAIZ"]


def local(ruta):
    if ruta.startswith("falso:"):
        return os.path.join(RAIZ, ruta[len("falso:"):])
    return ruta


def sha(ruta):
    with open(ruta, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


args = sys.argv[1:]
orden = args[0]
if orden == "listremotes":
    print("falso:")
elif orden == "copyto":
    origen, destino = local(args[1]), local(args[2])
    if os.environ.get("RCLONE_FALSO_FALLA") == "copiar":
        sys.exit(3)
    os.makedirs(os.path.dirname(destino) or ".", exist_ok=True)
    shutil.copyfile(origen, destino)
    if os.environ.get("RCLONE_FALSO_FALLA") == "corromper":
        with open(destino, "ab") as f:
            f.write(b"!")
elif orden == "check":
    a, b = local(args[1]), local(args[2])
    nombre = args[args.index("--include") + 1].lstrip("/").replace("\\", "")
    pa, pb = os.path.join(a, nombre), os.path.join(b, nombre)
    if not (os.path.isfile(pa) and os.path.isfile(pb)) or sha(pa) != sha(pb):
        print(f"ERROR : {nombre}: differ", file=sys.stderr)
        sys.exit(1)
elif orden == "about":
    print("Total:   15 GiB\nUsed:    1 GiB\nFree:    14 GiB")
else:
    sys.exit(f"orden desconocida: {orden}")
