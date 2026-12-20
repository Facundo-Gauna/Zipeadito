"""Interfaz de línea de comandos."""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

from zipeadito import (__version__, archivado, archivados, caches, config, duplicados, explorar, gitinfo, ia, idiomas,
                       limpieza, medios, organizar, pacman, vigilar)
from zipeadito import borrar as borrado
from zipeadito.escaneo import Escaner, Inventario, Proyecto
from zipeadito.util import (Preguntas, dentro_de, edad_texto, amarillo, gris, hace, humano, negrita, parse_edad,
                            parse_seleccion, parse_tamano, punto_de_pausa, rojo, uso_disco, verde)


# --- helpers ----------------------------------------------------------------------

def _escanear(args, cfg) -> Inventario:
    esc = Escaner(umbral_grande=parse_tamano(getattr(args, "grande", None) or cfg["grande"]),
                  incluir_ocultas=getattr(args, "ocultas", False) or cfg["incluir_ocultas"],
                  excluir=cfg["excluir"])
    inv = esc.escanear(args.ruta)
    if inv.errores:
        print(amarillo(f"({len(inv.errores)} carpetas sin permiso de lectura; las salteé)"))
    return inv


def _sin_uso(args, cfg) -> float:
    return parse_edad(getattr(args, "sin_uso", None) or cfg["sin_uso"])


def _rel(ruta: str, raiz: str) -> str:
    r = os.path.relpath(ruta, raiz)
    if r == ".":
        return os.path.basename(ruta)
    return ruta if r.startswith("..") else r


def _drive(args, cfg):
    remoto = getattr(args, "remoto", None) or cfg["drive"]["remoto"]
    if not remoto:
        return None
    from zipeadito.drive import Drive
    return Drive(remoto, getattr(args, "carpeta_drive", None) or cfg["drive"]["carpeta"])


def _uso_disco(ruta: str) -> str:
    usado, total, libre = uso_disco(ruta)
    return f"disco: {humano(usado)} usados de {humano(total)} ({usado * 100 / total:.0f}%), {humano(libre)} libres"


def _git_pendiente(ruta: str, inv: Inventario | None = None) -> list[tuple[str, gitinfo.EstadoGit]]:
    """Repos dentro de `ruta` (incluida) con trabajo que no está subido a ningún lado."""
    repos = [ruta]
    if inv is not None:
        repos += [p.ruta for p in inv.proyectos if p.ruta != ruta and dentro_de(p.ruta, ruta)]
    out = []
    for r in repos:
        e = gitinfo.revisar(r)
        if e is not None and not e.limpio:
            out.append((r, e))
    return out


# --- comandos -----------------------------------------------------------------------

def cmd_escanear(args, cfg) -> int:
    inv = _escanear(args, cfg)
    if args.json:
        _escaneo_json(inv)
    else:
        _escaneo_texto(args, cfg, inv, time.time() - _sin_uso(args, cfg))
    return 0


def _escaneo_json(inv) -> None:
    salida = {
        "raiz": inv.raiz, "bytes": inv.total.bytes,
        "proyectos": [{"ruta": p.ruta, "tipos": p.tipos, "bytes": p.total.bytes,
                       "bytes_dependencias": p.bytes_dependencias, "ultimo_uso": p.ultimo_uso,
                       "dependencias": [{"ruta": d.ruta, "tipo": d.regla.tipo, "bytes": d.medida.bytes}
                                        for d in p.dependencias]} for p in inv.proyectos],
        "dependencias_sueltas": [{"ruta": d.ruta, "bytes": d.medida.bytes} for d in inv.dependencias_sueltas],
        "grandes": [{"ruta": g.ruta, "bytes": g.bytes, "mtime": g.mtime} for g in inv.grandes],
    }
    print(json.dumps(salida, ensure_ascii=False, indent=2))


def _escaneo_texto(args, cfg, inv, limite: float) -> None:
    print(negrita(f"\n{inv.raiz}: {humano(inv.total.bytes)} en {inv.total.archivos} archivos "
                  f"(escaneado en {inv.segundos:.1f}s)"))
    print(gris(_uso_disco(inv.raiz)))
    if not inv.atime_confiable:
        print(amarillo("El disco está montado con noatime: no puedo saber cuándo se usaron las dependencias, "
                       "uso la fecha de cambios del proyecto."))

    inactivos = [p for p in inv.proyectos if p.ultimo_uso <= limite]
    print(negrita(f"\nProyectos: {len(inv.proyectos)} ({len(inactivos)} sin cambios hace más de "
                  f"{edad_texto(args.sin_uso or cfg['sin_uso'])})"))
    for p in inv.proyectos[: args.top]:
        estado = idiomas.traducir("inactivo") if p.ultimo_uso <= limite else idiomas.traducir("activo")
        ancho = max(len(idiomas.traducir("inactivo")), len(idiomas.traducir("activo")))
        marca = amarillo(estado.ljust(ancho)) if p.ultimo_uso <= limite else verde(estado.ljust(ancho))
        deps = idiomas.traducir(f", dependencias {humano(p.bytes_dependencias)}") if p.dependencias else ""
        print(f"  {marca} {humano(p.total.bytes):>9}  {_rel(p.ruta, inv.raiz)}  "
              + gris(idiomas.traducir(f"[{', '.join(p.tipos)}] último cambio {hace(p.ultimo_uso)}") + deps))
        if p.ultimo_uso <= limite and "git" in p.tipos:
            e = gitinfo.revisar(p.ruta)
            if e is not None and not e.limpio:
                print(amarillo(f"             git: {e.resumen()}"))
    if len(inv.proyectos) > args.top:
        print(gris(f"  … y {len(inv.proyectos) - args.top} más (usá --top)"))

    deps_inactivas = limpieza.candidatas(inv, _sin_uso(args, cfg))
    todas = inv.todas_las_dependencias()
    print(negrita(f"\nDependencias y builds regenerables: {humano(sum(d.medida.bytes for d in todas))} "
                  f"en {len(todas)} carpetas"))
    print(f"  de proyectos inactivos: {negrita(humano(sum(d.medida.bytes for d in deps_inactivas)))} "
          f"→ zipeadito clean {args.ruta}")

    if inv.grandes:
        print(negrita(f"\nArchivos de más de {args.grande or cfg['grande']}: {len(inv.grandes)}, "
                      f"{humano(sum(g.bytes for g in inv.grandes))}"))
        for g in inv.grandes[:10]:
            print(f"  {humano(g.bytes):>9}  {_rel(g.ruta, inv.raiz)}  " + gris(f"modificado {hace(g.mtime)}"))

    if args.estimar and inactivos:
        print(negrita("\nEstimación de compresión de proyectos inactivos (sin dependencias):"))
        total_antes = total_despues = 0
        for p in inactivos:
            excl = {d.ruta for d in p.dependencias}
            entradas = archivado.listar(p.ruta, excl)
            plan = archivado.elegir(p.ruta, entradas, cfg["formato"], cfg["nivel"])
            antes = sum(e.tam for e in entradas if e.tipo == "f")
            despues = antes * (plan.ratio_estimado or 1)
            total_antes += antes
            total_despues += despues
            print(f"  {humano(antes):>9} → ~{humano(despues):>9}  {_rel(p.ruta, inv.raiz)}  {gris(plan.formato)}")
        print(f"  Total: {humano(total_antes)} → ~{humano(total_despues)}")
    print()


def cmd_limpiar(args, cfg) -> int:
    preg = Preguntas(simular=args.simular)
    inv = _escanear(args, cfg)
    tipos = {"dependencias" if t == "dependencies" else t for t in args.tipo.split(",")} if args.tipo else None
    deps = limpieza.candidatas(inv, _sin_uso(args, cfg), tipos)
    print(gris(f"Filtro: proyectos sin cambios hace más de {edad_texto(args.sin_uso or cfg['sin_uso'])}"))
    limpieza.limpiar_dependencias(deps, inv, preg)
    return 0


def cmd_grandes(args, cfg) -> int:
    preg = Preguntas(simular=args.simular)
    inv = _escanear(args, cfg)
    drive = None
    if not args.simular:
        try:
            drive = _drive(args, cfg)
        except RuntimeError as e:
            print(amarillo(f"Drive no disponible: {e}"))
    limpieza.revisar_grandes(inv.grandes, inv, preg, drive)
    return 0


def cmd_medios(args, cfg) -> int:
    preg = Preguntas(simular=args.simular)
    clases = {c for c, on in (("imagen", args.imagenes), ("video", args.videos), ("audio", args.audio)) if on}
    if not clases:
        print("Elegí qué procesar: --images, --videos y/o --audio (nada se toca sin pedirlo).")
        return 2
    mcfg = dict(cfg["medios"])
    if args.lado:
        mcfg["lado_maximo"] = args.lado
    if args.calidad:
        mcfg["calidad_jpeg"] = args.calidad
    if args.crf:
        mcfg["crf_video"] = args.crf
    inv = _escanear(args, cfg)
    cands = medios.buscar(args.ruta, [p.ruta for p in inv.proyectos], args.incluir_proyectos,
                          parse_tamano(args.min_imagen), parse_tamano(args.min_video))
    if not args.incluir_proyectos and inv.proyectos:
        print(gris(f"No toco archivos dentro de proyectos ({len(inv.proyectos)}); usá --include-projects para incluirlos."))
    if not cands:
        print(verde("No encontré medios para optimizar."))
        return 0
    medios.optimizar(cands, mcfg, preg, clases, args.convertir)
    if args.simular:
        print(amarillo("\n[simulación] No se modificó ningún archivo."))
    return 0


def _unidades(args, cfg, inv: Inventario) -> list[tuple[str, Proyecto | None]]:
    raiz = inv.raiz
    if args.carpetas:
        por_ruta = {p.ruta: p for p in inv.proyectos}
        hijos = sorted(e.path for e in os.scandir(raiz)
                       if e.is_dir(follow_symlinks=False) and not e.name.startswith("."))
        return [(h, por_ruta.get(h)) for h in hijos]
    if any(p.ruta == raiz for p in inv.proyectos):
        return [(raiz, next(p for p in inv.proyectos if p.ruta == raiz))]
    limite = time.time() - _sin_uso(args, cfg)
    elegidos = [p for p in inv.proyectos if p.ultimo_uso <= limite]
    activos = len(inv.proyectos) - len(elegidos)
    if activos:
        print(gris(f"Dejo afuera {activos} proyecto(s) con cambios recientes "
                   f"(menos de {edad_texto(args.sin_uso or cfg['sin_uso'])})."))
    return [(p.ruta, p) for p in sorted(elegidos, key=lambda p: p.ruta)]


def cmd_comprimir(args, cfg) -> int:
    preg = Preguntas(simular=args.simular)
    inv = _escanear(args, cfg)
    unidades = _unidades(args, cfg, inv)
    if not unidades:
        print(verde("No hay carpetas para comprimir con esos filtros."))
        return 0
    drive = None
    if args.subir and not args.simular:
        drive = _drive(args, cfg)
        if drive is None:
            print(rojo("Para --upload configurá el remoto: --remote gdrive o [drive] remoto en la configuración."))
            return 2
    formato = args.formato or cfg["formato"]
    nivel = args.nivel or cfg["nivel"]
    todas = False
    ahorro = 0
    for ruta, proyecto in unidades:
        punto_de_pausa()
        excl = set()
        if proyecto and not args.con_dependencias:
            excl = {d.ruta for d in proyecto.dependencias}
        entradas = archivado.listar(ruta, excl)
        tam = sum(e.tam for e in entradas if e.tipo == "f")
        plan = archivado.elegir(ruta, entradas, formato, nivel, args.windows)
        destino = ruta_destino(args, inv.raiz, ruta)
        nombre = archivado.nombre_archivo(ruta, plan.formato)
        print(negrita(f"\n{_rel(ruta, inv.raiz)}") + f"  {humano(tam)}"
              + (gris(f", último cambio {hace(proyecto.ultimo_uso)}") if proyecto else ""))
        print(f"  formato: {plan.formato} (nivel {plan.nivel}) porque {plan.motivo}")
        if plan.ratio_estimado is not None:
            print(f"  tamaño estimado: ~{humano(tam * plan.ratio_estimado)}")
        if excl:
            print(gris(f"  sin dependencias regenerables ({humano(sum(d.medida.bytes for d in proyecto.dependencias))})"
                       " — usá --with-deps para incluirlas"))
        print(gris(f"  → {os.path.join(destino, nombre)}"))
        pendientes = _git_pendiente(ruta, inv)
        for r, e in pendientes:
            print(amarillo(f"  ⚠ git en {_rel(r, inv.raiz)}: {e.resumen()}"))
        if preg.simular:
            continue
        if pendientes and not preg.si_no(amarillo("  Hay trabajo de git que no está en ningún otro lado. "
                                                   "¿Comprimir igual?"), False):
            continue
        if not todas:
            r = preg.opcion("  ¿Comprimir?", {"s": "sí", "n": "no", "t": "sí a todas", "q": "terminar"}, "n")
            if r == "q":
                break
            if r == "n":
                continue
            todas = r == "t"
        for d in (proyecto.dependencias if proyecto and excl else []):
            if limpieza.falta_receta(d):
                lista = limpieza.anotar_paquetes(d)  # así el comprimido lleva qué había que reinstalar
                if lista:
                    print(gris(f"  anoté los paquetes de {os.path.basename(d.ruta)} en {os.path.basename(lista)}"))
        try:
            final = archivado.comprimir(ruta, destino, plan, excl)
        except (OSError, RuntimeError, ValueError) as e:
            print(rojo(f"  no se pudo: {e}"))
            continue
        tam_final = os.path.getsize(final)
        if tam_final >= tam:
            os.remove(final)
            print(amarillo(f"  comprimido no ahorra espacio ({humano(tam)} → {humano(tam_final)}); lo descarto"))
            continue
        print(verde(f"  listo y verificado: {humano(tam)} → {humano(tam_final)} "
                    f"({tam_final * 100 / max(tam, 1):.1f}% del original)"))
        item = archivados.anotar(ruta, final, plan.formato, tam, tam_final)
        subido = None
        if drive is not None:
            subido = drive.subir(final, relativo=os.path.dirname(_rel(ruta, inv.raiz)))
            if subido:
                archivados.actualizar(item, remoto=subido)
                print(verde(f"  subido y verificado en {subido}"))
        if args.borrar_original:
            aviso = " (las dependencias no están en el comprimido; se reinstalan)" if excl else ""
            if pendientes:
                aviso += "; OJO: tiene cambios de git sin subir"
            if preg.si_no(amarillo(f"  ¿Borrar la carpeta original {os.path.basename(ruta)}{aviso}?")):
                borrado.borrar_definitivo(ruta)
                archivados.actualizar(item, original_borrado=True)
                ahorro += tam + sum(d.medida.bytes for d in (proyecto.dependencias if proyecto and excl else []))
                ahorro -= tam_final
                print(verde("  carpeta original borrada"))
        if subido and args.borrar_original and preg.si_no("  ¿Borrar también el comprimido local (queda en Drive)?"):
            borrado.borrar_definitivo(final)
            archivados.actualizar(item, local="")
            ahorro += tam_final
    if preg.simular:
        print(amarillo("\n[simulación] No se creó ni borró nada."))
    elif ahorro:
        print(negrita(verde(f"\nEspacio liberado: {humano(ahorro)}")))
    return 0


def ruta_destino(args, raiz: str, carpeta: str) -> str:
    """Junto a la carpeta original, o en --destino respetando la estructura."""
    if not args.destino:
        return os.path.dirname(carpeta)
    rel = os.path.relpath(os.path.dirname(carpeta), raiz)
    base = os.path.realpath(os.path.expanduser(args.destino))
    return base if rel == "." else os.path.join(base, rel)


def cmd_subir(args, cfg) -> int:
    drive = _drive(args, cfg)
    if drive is None:
        print(rojo("Falta el remoto: --remote gdrive o [drive] remoto en la configuración."))
        return 2
    ok = True
    for a in args.archivos:
        destino = drive.subir(os.path.realpath(a), relativo=args.subcarpeta or "")
        print(verde(f"{a} → {destino}") if destino else rojo(f"falló {a}"))
        ok &= bool(destino)
    return 0 if ok else 1


def cmd_restaurar(args, cfg) -> int:
    """Desde un archivo local, desde lo anotado al comprimir (local o Drive) o desde una ruta de rclone."""
    preg = Preguntas()
    objetivo = args.objetivo
    origen = None          # carpeta original, si se sabe
    archivo = None         # comprimido local a extraer
    remoto = None          # comprimido en Drive a bajar
    if os.path.isfile(os.path.expanduser(objetivo)):
        archivo = os.path.realpath(os.path.expanduser(objetivo))
        conocidos = [i for i in archivados.cargar() if i["local"] == archivo]
        origen = conocidos[0]["origen"] if conocidos else None
    elif ":" in objetivo and not os.path.exists(objetivo) and not archivados.buscar(objetivo):
        remoto = objetivo  # ej: gdrive:Zipeadito/facultad/TP1.tar.zst
    else:
        items = archivados.buscar(objetivo)
        if not items:
            print(rojo(f"No encontré «{objetivo}» entre lo que comprimiste. Mirá la lista con: zipeadito archived"))
            return 1
        if len(items) > 1:
            print("Hay varios que coinciden:")
            for n, i in enumerate(items, 1):
                print(f"  {n}. {i['nombre']}  {gris(i['origen'])}")
            r = preg.texto("¿Cuál? (número, Enter para cancelar)")
            if not r.isdigit() or not 1 <= int(r) <= len(items):
                return 0
            items = [items[int(r) - 1]]
        item = items[0]
        origen = item["origen"]
        if item.get("local") and os.path.isfile(item["local"]):
            archivo = item["local"]
        elif item.get("remoto"):
            remoto = item["remoto"]
        else:
            print(rojo("No está el comprimido local y no figura subido a Drive."))
            return 1
    en = os.path.realpath(os.path.expanduser(args.en)) if args.en else (
        os.path.dirname(origen) if origen else
        os.path.dirname(archivo) if archivo else os.getcwd())
    if origen and not args.en and os.path.lexists(origen):
        print(rojo(f"Ya existe {origen}. No piso nada: elegí otro lugar con --to."))
        return 1
    print(f"Restaurar {negrita(os.path.basename(archivo or remoto))}"
          + (f" desde Drive ({remoto})" if remoto else "") + f" en {en}")
    if not preg.si_no("¿Sigo?", True):
        return 0
    bajado = None
    if remoto:
        import tempfile
        from zipeadito.drive import bajar
        os.makedirs(en, exist_ok=True)
        tmp = tempfile.mkdtemp(prefix=".zipeadito-descarga-", dir=en)
        try:
            bajado = archivo = bajar(remoto, tmp)
            print(verde("  descargado y verificado"))
        except (OSError, RuntimeError) as e:
            os.rmdir(tmp) if not os.listdir(tmp) else None
            print(rojo(f"  {e}"))
            return 1
    try:
        archivado.extraer(archivo, en)
    finally:
        if bajado:  # la copia descargada era temporal; en Drive sigue estando
            os.remove(bajado)
            os.rmdir(os.path.dirname(bajado))
    print(verde(f"Listo: extraído en {en}"))
    if origen and os.path.isdir(origen):  # volvió a su lugar: ya no figura como borrada
        for i in archivados.cargar():
            if i["origen"] == origen and i.get("original_borrado"):
                archivados.actualizar(i, original_borrado=False)
    if not remoto and archivo and preg.si_no(f"¿Borro el comprimido {os.path.basename(archivo)}?"):
        borrado.borrar_definitivo(archivo)
        for i in archivados.cargar():
            if i["local"] == archivo:
                archivados.actualizar(i, local="")
    return 0


def cmd_archivados(args, cfg) -> int:
    items = archivados.cargar()
    if not items:
        print("Todavía no comprimiste nada con Zipeadito.")
    for i in sorted(items, key=lambda x: x["fecha"]):
        donde = []
        if i.get("local") and os.path.isfile(i["local"]):
            donde.append("local")
        if i.get("remoto"):
            donde.append("Drive")
        print(f"{negrita(i['nombre'])}  {humano(i['bytes_original'])} → {humano(i['bytes'])}  "
              + (verde(" + ".join(donde)) if donde else rojo("no está en ningún lado"))
              + gris(f"  {time.strftime('%d/%m/%Y', time.localtime(i['fecha']))}"))
        print(gris(f"    era {i['origen']}" + (" (borrada)" if i.get("original_borrado") else "")
                   + (f"\n    en Drive: {i['remoto']}" if i.get("remoto") else "")))
    if items:
        print(gris("\nPara volver a tener una: zipeadito restore NAME"))
    return 0


def cmd_organizar(args, cfg) -> int:
    raiz = os.path.realpath(os.path.expanduser(args.ruta))
    preg = Preguntas(simular=args.simular)
    if args.plan:
        plan = organizar.plan_desde_archivo(raiz, args.plan)
    elif args.por == "type":
        plan = organizar.plan_por_tipo(raiz, _escanear(args, cfg).proyectos)
    elif args.por == "ai":
        if not ia.disponible():
            print(amarillo(ia.FALTA + " Sin IA podés usar --by names o --by type."))
            return 1
        args.guardar, args.mostrar = None, getattr(args, "mostrar", False)
        res = _consultar_ia(args, cfg)
        if res is None:
            return 1
        plan = organizar.plan_desde_ia(raiz, res)
    else:
        plan = organizar.plan_por_nombres(raiz)
    plan, problemas = organizar.validar(plan, raiz)
    for pr in problemas:
        print(amarillo(f"descarto: {pr}"))
    if not plan:
        print(verde("No encontré nada para reordenar con ese criterio."))
        return 0
    organizar.mostrar(plan, raiz)
    if args.exportar:
        organizar.exportar(plan, raiz, args.exportar)
        print(gris(f"\nPlan guardado en {args.exportar}: podés editarlo y aplicarlo con --plan"))
    if preg.simular:
        print(amarillo("\n[simulación] No se movió nada."))
        return 0
    organizar.aplicar(plan, raiz, preg)
    return 0


def cmd_deshacer(args, cfg) -> int:
    if args.registro:
        ruta = args.registro
    else:
        pendientes = [r for r in organizar.registros()]
        if not pendientes:
            print("No hay reorganizaciones para deshacer.")
            return 0
        ruta = pendientes[-1]
    return 1 if organizar.deshacer(ruta, Preguntas(simular=args.simular)) else 0


def cmd_duplicados(args, cfg) -> int:
    raiz = os.path.realpath(os.path.expanduser(args.ruta))
    grupos = duplicados.buscar(raiz, parse_tamano(args.min), args.ocultas or cfg["incluir_ocultas"])
    if grupos:
        duplicados.resolver(grupos, raiz, Preguntas(simular=args.simular))
    else:
        print(verde("No encontré archivos repetidos."))
    return 0


def cmd_caches(args, cfg) -> int:
    caches.revisar(Preguntas(simular=args.simular))
    return 0


def cmd_vigilar(args, cfg) -> int:
    vcfg = cfg["vigilar"]
    tope = args.tope or vcfg["tope"]
    rutas = args.rutas or vcfg["rutas"]
    if args.desinstalar:
        vigilar.desinstalar()
        return 0
    if args.instalar:
        return 0 if vigilar.instalar(tope, rutas, args.cada or vcfg["cada_horas"], Preguntas().si_no) else 1
    ofrecer = bool(vcfg.get("ofrecer_comprimir", True))
    pasado = vigilar.revisar(rutas, tope, args.notificar, ofrecer or args.comprimir)
    if not args.comprimir:
        return 0
    if not pasado:
        print(verde("Estás debajo del tope: no hace falta comprimir nada."))
        return 0
    donde = os.path.expanduser(args.en or vcfg.get("buscar_en") or "~")
    if not os.path.isdir(donde):
        print(rojo(f"No existe la carpeta {donde}."))
        return 2
    # Nunca comprime por su cuenta: primero pregunta si querés verlos y después pregunta por cada proyecto.
    if not Preguntas().si_no(f"\n¿Te muestro los proyectos sin uso en {donde} para comprimir? "
                             "Te pregunto por cada uno antes de tocar nada.", False):
        print(gris("No comprimí nada."))
        return 0
    sub = construir_parser().parse_args(["compress", donde] + (["--unused-for", args.sin_uso] if args.sin_uso else [])
                                        + (["--dry-run"] if args.simular else []))
    return cmd_comprimir(sub, cfg)


def _consultar_ia(args, cfg) -> dict | None:
    """Muestra qué se manda, pide permiso y devuelve el resultado (o None)."""
    icfg = dict(cfg["ia"])
    if args.proveedor:
        icfg["proveedor"] = {"command": "comando"}.get(args.proveedor, args.proveedor)
    if args.modelo:
        icfg["modelo"] = args.modelo
    if args.contenido:
        icfg["enviar_contenido"] = True
    if icfg["proveedor"] == "command":
        icfg["proveedor"] = "comando"  # así se llama en la configuración
    if icfg["proveedor"] in ("", "ninguno"):
        print("La IA está apagada. Usá --provider ollama (local) o anthropic, o configuralo en [ia].")
        return None
    inv = _escanear(args, cfg)
    datos = ia.resumen(inv, icfg["enviar_contenido"])
    if not datos:
        print("No encontré proyectos para clasificar.")
        return None
    que = "nombres de carpetas, tipos, tamaños, fechas y extensiones"
    if icfg["enviar_contenido"]:
        que += ", y el comienzo de cada README"
    destino = {"anthropic": "a la API de Anthropic", "ollama": "a tu Ollama local",
               "comando": f"al comando '{icfg['comando']}'"}.get(icfg["proveedor"], f"a {icfg['proveedor']}")
    print(f"Voy a mandar {que} ({len(datos)} proyectos) {destino}.")
    if args.mostrar:
        print(json.dumps(datos, ensure_ascii=False, indent=2))
    if not Preguntas().si_no("¿Sigo?"):
        return None
    try:
        res = ia.clasificar(datos, icfg)
    except Exception as e:
        print(rojo(f"Error con la IA: {e}"))
        return None
    return res


def cmd_ia(args, cfg) -> int:
    if not ia.disponible():
        print(amarillo(ia.FALTA))
        return 1
    if args.borrar_clave or args.clave:
        claves = ia.claves()
    if args.borrar_clave:
        claves.borrar("anthropic")
        print(verde("Clave de Anthropic borrada."))
        return 0
    if args.clave:
        import getpass
        valor = getpass.getpass("Pegá la clave de API de Anthropic (no se ve al escribir): ")
        permitir = False
        if not claves.hay_llavero():
            print(amarillo("No hay llavero del sistema (instalá el paquete keyring para usarlo)."))
            permitir = Preguntas().si_no("¿La guardo en un archivo que solo tu usuario puede leer?")
            if not permitir:
                return 1
        print(verde(f"Guardada en {claves.guardar('anthropic', valor, permitir)}."))
        return 0
    if args.probar:
        icfg = dict(cfg["ia"])
        icfg["proveedor"] = {"command": "comando"}.get(args.proveedor, args.proveedor) or icfg["proveedor"]
        icfg["modelo"] = args.modelo or icfg["modelo"]
        ok, msg = ia.probar(icfg)
        print(verde(msg) if ok else rojo(msg))
        return 0 if ok else 1
    res = _consultar_ia(args, cfg)
    if res is None:
        return 1
    for it in res.get("items", []):
        print(negrita(f"\n{it.get('ruta')}") + gris(f"  [{it.get('categoria', '?')}]"))
        print(f"  {it.get('descripcion', '')}")
        print(f"  sugerencia: {amarillo(it.get('accion', '?'))} — {it.get('motivo', '')}")
        if it.get("carpeta_sugerida"):
            print(gris(f"  quedaría mejor en: {it['carpeta_sugerida']}"))
    if res.get("grupos"):
        print(negrita("\nGrupos parecidos / posibles duplicados:"))
        for g in res["grupos"]:
            print(f"  {g.get('nombre')}: {', '.join(g.get('rutas', []))}  " + gris(g.get("motivo", "")))
    if args.guardar:
        with open(args.guardar, "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=2)
        print(gris(f"\nGuardado en {args.guardar}"))
    print(gris("\nSon solo sugerencias: no se movió ni borró nada."))
    return 0


def cmd_todo(args, cfg) -> int:
    """Asistente guiado: escanear, limpiar, grandes, medios, comprimir y subir."""
    preg = Preguntas(simular=args.simular)
    print(negrita("Paso 1/5: escaneo"))
    args.json, args.top, args.estimar = False, 15, False
    cmd_escanear(args, cfg)
    print(negrita("Paso 2/5: dependencias de proyectos inactivos"))
    inv = _escanear(args, cfg)
    limpieza.limpiar_dependencias(limpieza.candidatas(inv, _sin_uso(args, cfg)), inv, preg)
    print(negrita("\nPaso 3/5: archivos grandes"))
    inv = _escanear(args, cfg)
    drive = None
    try:
        drive = None if args.simular else _drive(args, cfg)
    except RuntimeError as e:
        print(amarillo(f"Drive no disponible: {e}"))
    limpieza.revisar_grandes(inv.grandes, inv, preg, drive)
    print(negrita("\nPaso 4/5: fotos, videos y audio (opcional)"))
    if preg.simular or preg.si_no("¿Querés revisar imágenes y audio sin comprimir fuera de los proyectos?"):
        cands = medios.buscar(args.ruta, [p.ruta for p in inv.proyectos], False,
                              parse_tamano("1M"), parse_tamano("200M"))
        medios.optimizar(cands, cfg["medios"], preg, {"imagen", "audio"}, False)
    print(negrita("\nPaso 5/5: comprimir proyectos inactivos"))
    for k, v in dict(formato=None, nivel=None, windows=False, carpetas=False, destino=None,
                     con_dependencias=False, borrar_original=True, subir=drive is not None).items():
        setattr(args, k, getattr(args, k, None) or v)
    cmd_comprimir(args, cfg)
    print(gris(_uso_disco(os.path.realpath(os.path.expanduser(args.ruta)))))
    return 0


def cmd_gui(args, cfg) -> int:
    try:
        from zipeadito_gui import main as abrir
    except ImportError:
        print(amarillo("La interfaz gráfica no está instalada (paquete zipeadito-gui). "
                       "Corré `zipeadito deps --install` o el instalador."))
        return 1
    return abrir()


def _listar_dependencias() -> list:
    from zipeadito import dependencias as dep
    g = dep.gestor()
    print(negrita(f"Sistema: {dep.plataforma.NOMBRE_SO} · gestor de paquetes: "
                  f"{dep.NOMBRE_GESTOR.get(g, g) if g else 'no encontré ninguno'}"))
    reqs = dep.requisitos()
    for grupo, titulo in dep.GRUPOS.items():
        print(negrita(f"\n{titulo}"))
        for r in (x for x in reqs if x.grupo == grupo):
            marca = verde("  ✓") if r.instalado else amarillo("  ✗")
            print(f"{marca} {idiomas.traducir(r.nombre):<16} {gris(idiomas.traducir(r.para))}")
    return [r for r in reqs if not r.instalado]


def cmd_dependencias(args, cfg) -> int:
    from zipeadito import dependencias as dep
    faltan = _listar_dependencias()
    if not faltan:
        print(verde("\nNo falta nada."))
        return 0
    if not args.instalar:
        print(gris("\nPara instalar lo que falta: zipeadito deps --install"))
        return 0
    preg = Preguntas()
    elegidos = [r for r in faltan if preg.si_no(f"¿Instalar {r.nombre} ({r.para})?", r.grupo == "base")]
    if not elegidos:
        return 0
    pasos, no = dep.plan(elegidos)
    for r, por in no:
        print(amarillo(f"{r.nombre}: no lo puedo instalar desde acá. {por}"))
    if not pasos:
        return 1
    print(negrita("\nVoy a correr:"))
    print(dep.describir(pasos))
    if not preg.si_no("¿Sigo?"):
        return 0
    res = dep.ejecutar(pasos, salida=lambda t: print(t, end=""))
    print()
    _listar_dependencias()
    return 0 if all(ok for _, ok in res) else 1


def cmd_historial(args, cfg) -> int:
    lineas = config.leer_registro()
    if args.buscar:
        lineas = [c for c in lineas if any(args.buscar.lower() in x.lower() for x in c)]
    if not lineas:
        print(gris(f"Todavía no hay nada anotado en {config.RUTA_REGISTRO}"))
        return 0
    for c in lineas[-args.n:]:
        fecha, accion, detalle = (c + ["", "", ""])[:3]
        extra = ""
        if len(c) >= 5 and c[3].isdigit():
            destino = idiomas.traducir("borrado para siempre") if c[4] == "definitivo" else c[4]
            extra = gris(f"  {humano(int(c[3]))} → ") + gris(destino)
        print(f"{gris(fecha)}  {negrita(accion):<10}  {detalle}{extra}")
    print(gris(f"\nRegistro completo: {config.RUTA_REGISTRO}"))
    return 0


def cmd_paquetes(args, cfg) -> int:
    if not pacman.disponible():
        print(rojo("Esto solo funciona en Arch Linux y derivadas (no encontré pacman)."))
        return 1
    todos = pacman.listar()
    filas = [f for f in todos if f[2]] if args.explicitos else todos
    filas = filas[:args.n]
    print(negrita("Paquetes por tamaño instalado"))
    for i, (nombre, tam, explicito, aur) in enumerate(filas, 1):
        tipo = " ".join(([idiomas.traducir("AUR")] if aur else [])
                        + [idiomas.traducir("explícito" if explicito else "dependencia")])
        print(f"{i:>4}  {humano(tam):>9}  {nombre:<32} {gris(tipo)}")
    print(f"Total: {len(todos)} paquetes, {humano(sum(f[1] for f in todos))}")
    viejos = pacman.pacnew()
    if viejos:
        print(amarillo(f"\nHay {len(viejos)} archivos .pacnew/.pacsave en /etc (configuraciones nuevas sin aplicar):"))
        for v in viejos:
            print(f"  {v}")
    if not args.desinstalar:
        return 0
    preg = Preguntas(simular=args.simular)
    elegidos = parse_seleccion(preg.texto("\n¿Cuáles desinstalo? (ej: 1,3,5-7; Enter = ninguno):"), len(filas))
    if not elegidos:
        print(gris("No elegiste ninguno."))
        return 0
    nombres = [filas[i - 1][0] for i in elegidos]
    print("Se ejecutará: pacman -Rns " + " ".join(nombres))
    try:
        todo = pacman.que_se_borraria(nombres)
    except OSError as e:
        print(rojo(str(e)))
        print(rojo("No se puede desinstalar así: no desinstalo nada."))
        return 1
    print(negrita("Pacman borraría estos paquetes (incluye lo que depende de ellos):"))
    for linea in todo:
        print(f"  {linea}")
    if preg.simular:
        print(gris("(simulación: no se desinstaló nada)"))
        return 0
    if not preg.si_no(f"¿Desinstalo estos {len(todo)} paquetes?"):
        return 0
    if pacman.desinstalar(nombres, preg):
        print(verde("Listo."))
    return 0


def cmd_explorar(args, cfg) -> int:
    return explorar.explorar(args.ruta, Preguntas(simular=args.simular), n=args.n, definitivo=args.definitivo)


def cmd_config(args, cfg) -> int:
    ruta = config.crear_plantilla()
    print(f"Configuración: {ruta}")
    print(f"Registro de cambios: {config.RUTA_REGISTRO}\n")
    _listar_dependencias()
    print(gris("\nPara instalar lo que falta: zipeadito deps --install"))
    return 0


# --- parser --------------------------------------------------------------------------

# --- nombres en español (alias ocultos) ---------------------------------------------
# Zipeadito habla inglés por defecto: los comandos y opciones se llaman en inglés. Los nombres de
# antes siguen andando (scripts, el aviso de disco ya instalado) porque se traducen antes de parsear;
# la ayuda no los muestra.

COMANDOS_ES = {
    "escanear": "scan", "limpiar": "clean", "grandes": "big", "medios": "media", "comprimir": "compress",
    "subir": "upload", "restaurar": "restore", "archivados": "archived", "organizar": "organize",
    "deshacer": "undo", "duplicados": "duplicates", "vigilar": "watch", "ia": "ai", "todo": "wizard",
    "dependencias": "deps", "historial": "history", "paquetes": "packages", "explorar": "explore",
}
OPCIONES_ES = {
    "--simular": "--dry-run", "--sin-uso": "--unused-for", "--ocultas": "--hidden", "--idioma": "--language",
    "--grande": "--big", "--estimar": "--estimate", "--tipo": "--type", "--remoto": "--remote",
    "--carpeta-drive": "--drive-folder", "--borrar-original": "--delete-original", "--subir": "--upload",
    "--formato": "--format", "--nivel": "--level", "--carpetas": "--folders", "--destino": "--dest",
    "--con-dependencias": "--with-deps", "--en": "--to", "--por": "--by", "--exportar": "--export",
    "--proveedor": "--provider", "--modelo": "--model", "--contenido": "--content", "--mostrar": "--show",
    "--guardar": "--save", "--clave": "--key", "--borrar-clave": "--delete-key", "--probar": "--test",
    "--notificar": "--notify", "--instalar": "--install", "--cada": "--every", "--desinstalar": "--uninstall",
    "--comprimir": "--compress", "--tope": "--limit", "--definitivo": "--permanent", "--buscar": "--search",
    "--explicitos": "--explicit", "--imagenes": "--images", "--convertir": "--convert",
    "--incluir-proyectos": "--include-projects", "--lado": "--max-side", "--calidad": "--quality",
    "--min-imagen": "--min-image", "--subcarpeta": "--subfolder",
}
_CON_VALOR_GLOBAL = {"--config", "--language", "--idioma"}


def traducir_argv(argv: list[str]) -> list[str]:
    """Pasa a inglés los nombres de comandos y opciones en español (incluido --opcion=valor)."""
    out, comando_visto, i = [], False, 0
    while i < len(argv):
        a = argv[i]
        if a == "--":
            out.extend(argv[i:])
            break
        if a.startswith("--"):
            nombre, igual, valor = a.partition("=")
            out.append(OPCIONES_ES.get(nombre, nombre) + igual + valor)
            if nombre in _CON_VALOR_GLOBAL and not igual and not comando_visto and i + 1 < len(argv):
                out.append(argv[i + 1])
                i += 1
        elif not comando_visto and not a.startswith("-"):
            comando_visto = True
            out.append(COMANDOS_ES.get(a, a))
        else:
            out.append(a)
        i += 1
    return out


def _por(valor: str) -> str:
    return {"nombres": "names", "tipo": "type", "ia": "ai"}.get(valor, valor)


def _proveedor(valor: str) -> str:
    return {"comando": "command"}.get(valor, valor)


def _metavars_en_ingles(parser: argparse.ArgumentParser) -> None:
    """Por defecto argparse usa el nombre interno (en español) como metavar: lo pasamos al nombre de la opción."""
    pila = [parser]
    while pila:
        p = pila.pop()
        for a in p._actions:
            if isinstance(a, argparse._SubParsersAction):
                pila.extend(a.choices.values())
            elif a.option_strings and a.nargs != 0 and a.metavar is None and a.choices is None:
                a.metavar = max(a.option_strings, key=len).lstrip("-").replace("-", "_").upper()


def construir_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="zipeadito", description=(
        "Libera espacio: limpia dependencias viejas, revisa archivos grandes, achica medios, "
        "comprime cada proyecto por separado y lo sube a Drive. Nada se borra sin preguntar."))
    p.add_argument("--version", action="version", version=f"zipeadito {__version__}")
    p.add_argument("--config", help="archivo de configuración alternativo")
    p.add_argument("--language", dest="idioma", choices=sorted(idiomas.IDIOMAS),
                   help="idioma de los mensajes (por defecto inglés, o el de la configuración)")
    sub = p.add_subparsers(dest="comando", required=True)

    def con_ruta(nombre, ayuda):
        s = sub.add_parser(nombre, help=ayuda, description=ayuda)
        s.add_argument("ruta", metavar="path", nargs="?", default=".",
                       help="carpeta a revisar (por defecto, la actual)")
        s.add_argument("--unused-for", dest="sin_uso",
                       help="antigüedad mínima para considerar inactivo un proyecto (30d, 6m, 1a)")
        s.add_argument("--hidden", dest="ocultas", action="store_true",
                       help="entrar también a carpetas ocultas fuera de proyectos")
        return s

    def simular(s, ayuda=None):
        s.add_argument("--dry-run", dest="simular", action="store_true", **({"help": ayuda} if ayuda else {}))

    s = con_ruta("scan", "Muestra qué ocupa espacio, sin tocar nada")
    s.add_argument("--big", dest="grande", help="umbral de archivo grande (ej: 500M, 2G)")
    s.add_argument("--top", type=int, default=25, help="cuántos proyectos listar")
    s.add_argument("--estimate", dest="estimar", action="store_true",
                   help="estimar cuánto achicaría comprimir los inactivos")
    s.add_argument("--json", action="store_true", help="salida en JSON")
    s.set_defaults(func=cmd_escanear)

    s = con_ruta("clean", "Borra dependencias y builds regenerables (node_modules, .venv, target…)")
    s.add_argument("--type", dest="tipo", help="solo estos tipos: dependencies,cache,build")
    simular(s, "mostrar sin borrar")
    s.set_defaults(func=cmd_limpiar)

    s = con_ruta("big", "Pregunta por cada archivo grande si lo seguís necesitando")
    s.add_argument("--big", dest="grande", help="umbral (por defecto 500M)")
    s.add_argument("--remote", dest="remoto", help="remoto de rclone para ofrecer subir a Drive")
    simular(s)
    s.set_defaults(func=cmd_grandes)

    s = con_ruta("media", "Achica imágenes, recomprime videos y pasa WAV a FLAC (solo lo que pidas)")
    s.add_argument("--images", dest="imagenes", action="store_true")
    s.add_argument("--videos", action="store_true")
    s.add_argument("--audio", action="store_true", help="WAV/AIFF → FLAC (sin pérdida)")
    s.add_argument("--convert", dest="convertir", action="store_true",
                   help="permitir cambiar formato (BMP/TIFF → PNG)")
    s.add_argument("--include-projects", dest="incluir_proyectos", action="store_true",
                   help="tocar también medios dentro de proyectos")
    s.add_argument("--max-side", dest="lado", type=int, help="lado máximo en píxeles (por defecto 2560)")
    s.add_argument("--quality", dest="calidad", type=int, help="calidad JPEG (por defecto 85)")
    s.add_argument("--crf", type=int, help="CRF de video (por defecto 28)")
    s.add_argument("--min-image", dest="min_imagen", default="1M", help="ignorar imágenes más chicas (por defecto 1M)")
    s.add_argument("--min-video", default="200M", help="ignorar videos más chicos (por defecto 200M)")
    simular(s)
    s.set_defaults(func=cmd_medios)

    s = con_ruta("compress", "Comprime cada proyecto (o subcarpeta) por separado y lo verifica")
    s.add_argument("--format", dest="formato", choices=("auto",) + archivado.FORMATOS)
    s.add_argument("--level", dest="nivel", choices=archivado.NIVELES)
    s.add_argument("--windows", action="store_true", help="preferir un formato cómodo de abrir en Windows (7z)")
    s.add_argument("--folders", dest="carpetas", action="store_true",
                   help="comprimir cada subcarpeta directa de RUTA, sea proyecto o no")
    s.add_argument("--dest", dest="destino", help="dónde dejar los comprimidos (por defecto, junto a cada carpeta)")
    s.add_argument("--with-deps", dest="con_dependencias", action="store_true",
                   help="incluir node_modules, .venv, etc.")
    s.add_argument("--delete-original", dest="borrar_original", action="store_true",
                   help="ofrecer borrar la carpeta original después de verificar")
    s.add_argument("--upload", dest="subir", action="store_true", help="subir cada comprimido a Drive con rclone")
    s.add_argument("--remote", dest="remoto", help="remoto de rclone (ej: gdrive)")
    s.add_argument("--drive-folder", dest="carpeta_drive", help="carpeta dentro de Drive (por defecto Zipeadito)")
    simular(s)
    s.set_defaults(func=cmd_comprimir)

    s = sub.add_parser("upload", help="Sube archivos a Drive con rclone (sin duplicar si ya están)")
    s.add_argument("archivos", metavar="files", nargs="+")
    s.add_argument("--remote", dest="remoto")
    s.add_argument("--drive-folder", dest="carpeta_drive")
    s.add_argument("--subfolder", dest="subcarpeta", help="subcarpeta dentro de la carpeta de Drive")
    s.set_defaults(func=cmd_subir)

    s = sub.add_parser("restore", help="Vuelve a dejar una carpeta comprimida donde estaba (local o desde Drive)")
    s.add_argument("objetivo", metavar="target",
                   help="nombre (ver `zipeadito archived`), archivo comprimido o remoto:ruta de rclone")
    s.add_argument("--to", dest="en", help="carpeta donde extraer (por defecto, donde estaba la original)")
    s.set_defaults(func=cmd_restaurar)

    s = sub.add_parser("archived", help="Lista lo que comprimiste y dónde está (local, Drive)")
    s.set_defaults(func=cmd_archivados)

    s = con_ruta("organize", "Agrupa carpetas parecidas en subcarpetas, con plan previo y deshacer")
    s.add_argument("--by", dest="por", type=_por, choices=("names", "type", "ai"), default="names",
                   help="names: TP1, TP2 → TP/; type: python/, web-js/…; ai: lo que sugiera el modelo")
    s.add_argument("--plan", help="aplicar un plan guardado (JSON) en lugar de calcular uno")
    s.add_argument("--export", dest="exportar", help="guardar el plan en un JSON para revisarlo o editarlo")
    s.add_argument("--provider", dest="proveedor", type=_proveedor, choices=("anthropic", "ollama", "command"),
                   help="con --by ai")
    s.add_argument("--model", dest="modelo")
    s.add_argument("--content", dest="contenido", action="store_true", help="con --by ai: mandar el comienzo del README")
    s.add_argument("--show", dest="mostrar", action="store_true", help="con --by ai: mostrar lo que se envía")
    simular(s)
    s.set_defaults(func=cmd_organizar)

    s = sub.add_parser("undo", help="Vuelve atrás la última reorganización")
    s.add_argument("registro", metavar="log", nargs="?", help="registro concreto (por defecto, el último)")
    simular(s)
    s.set_defaults(func=cmd_deshacer)

    s = con_ruta("duplicates", "Busca archivos repetidos y deja una sola copia (o enlaces duros)")
    s.add_argument("--min", default="1M", help="ignorar archivos más chicos (por defecto 1M)")
    simular(s)
    s.set_defaults(func=cmd_duplicados)

    s = sub.add_parser("caches", help="Vacía cachés de pacman, AUR, npm, pip, cargo, Docker, etc.")
    simular(s, "solo medir")
    s.set_defaults(func=cmd_caches)

    s = sub.add_parser("watch", help="Avisa si el disco pasa tu tope (no borra nada)")
    s.add_argument("rutas", metavar="paths", nargs="*",
                   help="discos a revisar (por defecto el del sistema y tu carpeta personal)")
    s.add_argument("--limit", dest="tope", type=float, help="porcentaje (por defecto 80)")
    s.add_argument("--notify", dest="notificar", action="store_true",
                   help="mandar también una notificación de escritorio")
    s.add_argument("--install", dest="instalar", action="store_true",
                   help="revisar solo, cada cierto tiempo (systemd, Programador de tareas o launchd)")
    s.add_argument("--every", dest="cada", type=int, help="con --install: cada cuántas horas (por defecto 6)")
    s.add_argument("--uninstall", dest="desinstalar", action="store_true", help="sacar la revisión automática")
    s.add_argument("--compress", dest="comprimir", action="store_true",
                   help="si pasaste el tope, ofrecer comprimir proyectos sin uso (pregunta por cada uno)")
    s.add_argument("--to", dest="en",
                   help="con --compress: dónde buscar los proyectos (por defecto tu carpeta personal)")
    s.add_argument("--unused-for", dest="sin_uso", help="con --compress: antigüedad mínima (30d, 6m, 1a)")
    simular(s, "con --compress: mostrar sin comprimir")
    s.set_defaults(func=cmd_vigilar)

    s = con_ruta("ai", "Pide a un modelo de IA que clasifique tus proyectos y sugiera qué hacer")
    s.add_argument("--provider", dest="proveedor", type=_proveedor, choices=("anthropic", "ollama", "command"))
    s.add_argument("--model", dest="modelo")
    s.add_argument("--content", dest="contenido", action="store_true", help="mandar también el comienzo del README")
    s.add_argument("--show", dest="mostrar", action="store_true", help="mostrar exactamente lo que se envía")
    s.add_argument("--save", dest="guardar", help="guardar el resultado en un JSON")
    s.add_argument("--key", dest="clave", action="store_true",
                   help="guardar la clave de Anthropic en el llavero del sistema")
    s.add_argument("--delete-key", dest="borrar_clave", action="store_true", help="borrar la clave guardada")
    s.add_argument("--test", dest="probar", action="store_true", help="probar la conexión sin mandar tus datos")
    s.set_defaults(func=cmd_ia)

    s = sub.add_parser("gui", help="Abre la interfaz gráfica")
    s.set_defaults(func=cmd_gui)

    s = con_ruta("wizard", "Asistente paso a paso con todo lo anterior")
    s.add_argument("--big", dest="grande")
    s.add_argument("--remote", dest="remoto")
    s.add_argument("--drive-folder", dest="carpeta_drive")
    simular(s)
    s.set_defaults(func=cmd_todo)

    s = sub.add_parser("deps", help="Muestra qué falta en esta compu y lo instala si querés")
    s.add_argument("--install", dest="instalar", action="store_true",
                   help="preguntar por cada cosa que falta e instalarla")
    s.set_defaults(func=cmd_dependencias)

    s = sub.add_parser("history", help="Muestra lo que Zipeadito borró, movió o comprimió (fecha, ruta, tamaño y destino)")
    s.add_argument("-n", type=int, default=50, help="cuántas líneas mostrar (las últimas; por defecto 50)")
    s.add_argument("--search", dest="buscar",
                   help="mostrar solo las líneas que contengan este texto (ej: una fecha o una ruta)")
    s.set_defaults(func=cmd_historial)

    s = sub.add_parser("packages", help="Lista los paquetes de pacman por tamaño y permite desinstalarlos (solo Arch)")
    s.add_argument("-n", type=int, default=25, help="cuántos paquetes mostrar (por defecto 25)")
    s.add_argument("--explicit", dest="explicitos", action="store_true",
                   help="solo los que instalaste vos (no dependencias)")
    s.add_argument("--uninstall", dest="desinstalar", action="store_true",
                   help="elegir cuáles desinstalar (pacman -Rns)")
    simular(s, "mostrar lo que haría sin desinstalar nada")
    s.set_defaults(func=cmd_paquetes)

    s = sub.add_parser("explore", help="Explorador interactivo del disco: qué ocupa más, y borrar lo que elijas")
    s.add_argument("ruta", metavar="path", nargs="?", default="~",
                   help="carpeta por donde empezar (por defecto tu carpeta personal)")
    s.add_argument("-n", type=int, default=30, help="cuántas filas mostrar (por defecto 30)")
    s.add_argument("--permanent", dest="definitivo", action="store_true",
                   help="borrar sin pasar por la papelera (se puede cambiar con p)")
    simular(s, "mostrar lo que haría sin borrar nada")
    s.set_defaults(func=cmd_explorar)

    s = sub.add_parser("config", help="Crea la configuración y revisa qué herramientas faltan")
    s.set_defaults(func=cmd_config)
    _metavars_en_ingles(p)
    return p


def _idioma_previo(argv: list[str]) -> tuple[str | None, str | None]:
    """Mira --config y --language antes de armar el parser, así la ayuda ya sale en el idioma elegido."""
    previo = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    previo.add_argument("--config")
    previo.add_argument("--language", dest="idioma")
    conocidos, _ = previo.parse_known_args(argv)
    return conocidos.config, conocidos.idioma


def main(argv: list[str] | None = None) -> int:
    argv = traducir_argv(sys.argv[1:] if argv is None else list(argv))
    ruta_cfg, idioma = _idioma_previo(argv)
    try:
        cfg = config.cargar(ruta_cfg)
    except (OSError, ValueError):
        cfg = None  # el error se muestra más abajo, ya en el idioma que corresponda
    idiomas.activar(idioma if idioma in idiomas.IDIOMAS
                    else idiomas.detectar((cfg or {}).get("idioma")))
    with idiomas.salida_traducida():
        return _main(argv, cfg)


def _main(argv: list[str], cfg: dict | None) -> int:
    argv = traducir_argv(argv)
    parser = construir_parser()
    idiomas.traducir_ayuda(parser)
    args = parser.parse_args(argv)
    if cfg is None:
        cfg = config.cargar(args.config)
    if hasattr(args, "ruta") and not os.path.isdir(os.path.expanduser(args.ruta)):
        print(rojo(f"No existe la carpeta {args.ruta}"))
        return 2
    try:
        return args.func(args, cfg)
    except BrokenPipeError:  # ej: zipeadito scan | head
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 0
    except KeyboardInterrupt:
        print(amarillo("\nCancelado. Lo que estaba a medio comprimir se descartó."))
        return 130
    except (RuntimeError, ValueError, OSError) as e:
        print(rojo(f"Error: {e}"))
        return 1
