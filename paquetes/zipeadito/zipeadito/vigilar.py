"""Aviso cuando el disco pasa tu límite. Solo informa y sugiere: nunca borra nada."""
from __future__ import annotations

import os
import shlex
import subprocess
import sys

from xml.sax.saxutils import escape

from zipeadito import caches, plataforma
from zipeadito.util import amarillo, hay, humano, negrita, uso_disco, verde

UNIDAD = os.path.join(os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")), "systemd", "user")
NOMBRE = "zipeadito-vigilar"


def uso(ruta: str) -> tuple[int, int, float]:
    usado, total, _ = uso_disco(ruta)
    return usado, total, usado * 100 / total if total else 0.0


def discos(rutas: list[str]) -> list[str]:
    """Una ruta por sistema de archivos (en Arch / y /home suelen ser el mismo)."""
    vistos, out = set(), []
    for r in rutas:
        r = os.path.realpath(os.path.expanduser(r))
        try:
            dev = os.stat(r).st_dev
        except OSError:
            continue
        if dev not in vistos:
            vistos.add(dev)
            out.append(r)
    return out


def sugerencias(ofrecer_comprimir: bool = False) -> list[str]:
    out = []
    if ofrecer_comprimir:
        out.append("comprimir proyectos sin uso, preguntándote por cada uno: `zipeadito vigilar --comprimir`")
    tams = []
    for c in caches.catalogo():
        if c.rutas and not c.medir_con and (c.vaciar_rutas or (c.programa and hay(c.programa))):
            t = sum(caches.tamano_carpeta(r) for r in c.rutas)
            if t >= 100 * 1024 * 1024:
                tams.append((t, c.nombre))
    tams.sort(reverse=True)
    if tams:
        out.append("cachés que podés vaciar con `zipeadito caches`: "
                   + ", ".join(f"{n} {humano(t)}" for t, n in tams[:4]))
    out.append("dependencias de proyectos viejos: `zipeadito limpiar ~`")
    out.append("todo guiado (archivos grandes, medios, comprimir y subir): `zipeadito todo ~`")
    return out


def revisar(rutas: list[str], tope: float, notificar_escritorio: bool = False,
            ofrecer_comprimir: bool = False) -> bool:
    """Devuelve True si algún disco pasó el tope. Solo informa: nunca borra ni comprime."""
    pasado = False
    for r in discos(rutas):
        usado, total, pct = uso(r)
        linea = f"{r}: {pct:.0f}% usado ({humano(usado)} de {humano(total)}, tope {tope:g}%)"
        if pct >= tope:
            pasado = True
            print(amarillo(negrita(linea)))
            # cuánto hay que liberar para volver debajo del tope
            sobra = usado - total * tope / 100
            print(f"  Para bajar del {tope:g}% hay que liberar unos {humano(sobra)}.")
            if notificar_escritorio:
                que = ("abrí Zipeadito: te propone qué limpiar y qué comprimir." if ofrecer_comprimir
                       else "abrí Zipeadito para ver qué limpiar.")
                plataforma.notificar(f"Disco al {pct:.0f}%",
                                     f"{r} pasó tu tope de {tope:g}%. Liberá unos {humano(sobra)}: {que}")
        else:
            print(verde(linea))
    if pasado:
        print(negrita("Ideas (no borré nada):"))
        for s in sugerencias(ofrecer_comprimir):
            print(f"  - {s}")
    return pasado


NOMBRE_MAC = "com.zipeadito.vigilar"


def _lanzador(tope: float, rutas: list[str]) -> str:
    """Programita que corre el aviso; igual en los tres sistemas (evita líos de comillas y PYTHONPATH)."""
    codigo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    args = ["vigilar", "--notificar", "--tope", f"{tope:g}", *rutas]
    return ("# Creado por `zipeadito vigilar --instalar`. Se borra con --desinstalar.\n"
            "import sys\n"
            f"sys.path.insert(0, {codigo!r})\n"
            "from zipeadito.cli import main\n"
            f"sys.exit(main({args!r}))\n")


def plan_instalacion(tope: float, rutas: list[str], horas: int) -> tuple[dict[str, str], list[list[str]]]:
    """Archivos a crear y comandos a correr para que el aviso se ejecute solo."""
    rutas = [os.path.realpath(os.path.expanduser(r)) for r in rutas]  # el sistema no entiende "~"
    horas = max(1, int(horas))
    estado = plataforma.carpeta_estado()
    app = plataforma.EMPAQUETADO  # la app sin Python se llama a sí misma con «vigilar ...»
    orden = ["vigilar", "--notificar", "--tope", f"{tope:g}", *rutas]
    if plataforma.ES_WINDOWS:
        cada = ["/SC", "HOURLY", "/MO", str(horas)] if horas < 24 else ["/SC", "DAILY", "/MO", str(max(1, horas // 24))]
        if app:
            marca = os.path.join(estado, "vigilar-activo.txt")
            tr = subprocess.list2cmdline([sys.executable, *orden])
            return ({marca: "Aviso de disco activado desde la app de Zipeadito. Se borra con --desinstalar.\n"},
                    [["schtasks", "/Create", "/F", "/TN", NOMBRE, *cada, "/TR", tr]])
        lanzador = os.path.join(estado, "vigilar.pyw")
        pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        py = pyw if os.path.isfile(pyw) else sys.executable  # pythonw: sin ventana negra
        return ({lanzador: _lanzador(tope, rutas)},
                [["schtasks", "/Create", "/F", "/TN", NOMBRE, *cada, "/TR", f'"{py}" "{lanzador}"']])
    lanzador = os.path.join(estado, "vigilar.py")
    programa = [sys.executable, *orden] if app else [sys.executable, lanzador]
    propios = {} if app else {lanzador: _lanzador(tope, rutas)}
    if plataforma.ES_MAC:
        plist = os.path.join(plataforma.CASA, "Library", "LaunchAgents", f"{NOMBRE_MAC}.plist")
        argumentos = "".join(f"<string>{escape(a)}</string>" for a in programa)
        texto = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>{NOMBRE_MAC}</string>
  <key>ProgramArguments</key>
  <array>{argumentos}</array>
  <key>StartInterval</key><integer>{horas * 3600}</integer>
  <key>RunAtLoad</key><true/>
</dict>
</plist>
"""
        return ({**propios, plist: texto},
                [["launchctl", "bootstrap", f"gui/{os.getuid()}", plist]])
    servicio = os.path.join(UNIDAD, f"{NOMBRE}.service")
    timer = os.path.join(UNIDAD, f"{NOMBRE}.timer")
    return ({**propios,
             servicio: f"""[Unit]
Description=zipeadito: aviso si el disco pasa el {tope:g}%

[Service]
Type=oneshot
ExecStart={shlex.join(programa)}
""",
             timer: f"""[Unit]
Description=Revisa el uso del disco cada {horas} h

[Timer]
OnBootSec=10min
OnUnitActiveSec={horas}h
Persistent=true

[Install]
WantedBy=timers.target
"""},
            [["systemctl", "--user", "daemon-reload"],
             ["systemctl", "--user", "enable", "--now", f"{NOMBRE}.timer"]])


def describir(tope: float, rutas: list[str], horas: int) -> str:
    archivos, comandos = plan_instalacion(tope, rutas, horas)
    como = {"Windows": "una tarea del Programador de tareas", "macOS": "un agente de launchd",
            "Linux": "un temporizador de systemd de tu usuario"}[plataforma.NOMBRE_SO]
    partes = [f"Voy a crear {como} (sin permisos de administrador). Archivos:"]
    for ruta, texto in archivos.items():
        partes.append(f"\n# {ruta}\n{texto}")
    partes.append("Comandos: " + " ; ".join(" ".join(c) for c in comandos))
    return "\n".join(partes)


def instalar(tope: float, rutas: list[str], horas: int, confirmar) -> bool:
    archivos, comandos = plan_instalacion(tope, rutas, horas)
    print(describir(tope, rutas, horas))
    if not confirmar("¿Lo activo?"):
        return False
    for ruta, texto in archivos.items():
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        with open(ruta, "w", encoding="utf-8") as f:
            f.write(texto)
    if plataforma.ES_MAC:  # si ya estaba cargado, lo descargo para recargarlo con los datos nuevos
        subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}", list(archivos)[-1]],
                       capture_output=True, check=False)
    ok = True
    for c in comandos:
        try:
            ok &= subprocess.run(c).returncode == 0
        except OSError as e:
            print(amarillo(f"no pude correr {c[0]}: {e}"))
            ok = False
    if ok:
        print(verde(f"Listo: revisa cada {horas} h y te avisa con una notificación si pasás el {tope:g}%. "
                    "Para sacarlo: zipeadito vigilar --desinstalar"))
    else:
        print(amarillo("El sistema no pudo activarlo. Los comandos de arriba se pueden correr a mano, "
                       "o sacalo con: zipeadito vigilar --desinstalar"))
    return ok


def desinstalar() -> None:
    archivos, _ = plan_instalacion(80, [], 6)
    try:
        if plataforma.ES_WINDOWS:
            subprocess.run(["schtasks", "/Delete", "/F", "/TN", NOMBRE], capture_output=True, check=False)
        elif plataforma.ES_MAC:
            subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}", list(archivos)[-1]],
                           capture_output=True, check=False)
        else:
            subprocess.run(["systemctl", "--user", "disable", "--now", f"{NOMBRE}.timer"],
                           capture_output=True, check=False)
    except OSError:
        pass
    for ruta in archivos:
        if os.path.exists(ruta):
            os.remove(ruta)
    if plataforma.ES_LINUX:
        subprocess.run(["systemctl", "--user", "daemon-reload"], capture_output=True, check=False)
    print(verde("Aviso automático desactivado y sus archivos borrados."))


def instalado() -> bool:
    return any(os.path.exists(r) for r in plan_instalacion(80, [], 6)[0])
