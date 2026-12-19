"""Interfaz gráfica de Zipeadito (Tkinter: viene con Python en Windows y macOS; en Arch, `pacman -S tk`).

Usa el mismo código que la línea de comandos, con las mismas confirmaciones, que acá aparecen como
ventanitas. El recorrido está pensado en cuatro pasos: Analizar → Liberar → Comprimir → Ordenar.
El aspecto retro sale de zipeadito_gui/tema.py.
"""
from __future__ import annotations

import ctypes
import io
import os
import queue
import subprocess
import sys
import threading
import time
import traceback

try:
    import tkinter as tk
    from tkinter import filedialog, ttk
except ImportError:  # pragma: no cover
    tk = None

from zipeadito import (__version__, archivado, archivados, borrar, caches, config, dependencias, explorar, gitinfo,
                       ia, idiomas, limpieza, organizar, pacman, plataforma, util)
from zipeadito import vigilar as aviso
from zipeadito.escaneo import Escaner
from zipeadito.util import edad_texto, hace, humano, sin_colores

if tk is not None:
    from zipeadito_gui import tema
    from zipeadito_gui.tema import ESTADO, F, estado_uso

MODELOS = {"anthropic": ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"],
           "ollama": ["llama3.2", "qwen2.5", "mistral", "gemma3"], "comando": [""], "ninguno": [""]}
EDADES_BASE = {"1 mes": "1m", "3 meses": "3m", "6 meses": "6m", "1 año": "1a", "2 años": "2a"}
EDADES = dict(EDADES_BASE)
IDIOMAS = {"auto": "Automático (el del sistema)", "es": "Español", "en": "English"}
PASOS = [("Analizar", "lupa", "Mirá cuánto podés recuperar"), ("Liberar", "escoba", "Borrá lo que se recrea"),
         ("Comprimir", "caja", "Guardá lo que no usás"), ("Ordenar", "carpetas", "Agrupá tus carpetas")]
HERRAMIENTAS = ["Google Drive", "IA", "Aviso de disco", "Programas", "Ajustes"]


# --- puente entre el hilo de trabajo y la ventana ----------------------------------------------

class _Salida(io.TextIOBase):
    """Recibe los print() del trabajo (ya traducidos) y los manda a la ventana."""

    def __init__(self, cola: queue.Queue):
        self.cola = cola

    def write(self, texto: str) -> int:
        if texto:
            self.cola.put(("log_listo", sin_colores(texto)))
        return len(texto)

    def flush(self) -> None:
        pass

    def isatty(self) -> bool:
        return False


class _YaConfirmado(util.Preguntas):
    """Para explorar.borrar_seleccion: la ventana ya hizo la pregunta general; las de zona delicada sí salen."""

    def __init__(self):
        super().__init__()
        self._general = True

    def si_no(self, texto: str, defecto: bool = False) -> bool:
        if self._general:
            self._general = False
            return True
        return super().si_no(texto, defecto)


class _Puente:
    """Lo que util.Preguntas llama cuando hay interfaz: pide la respuesta a la ventana y espera."""

    def __init__(self, app: "App"):
        self.app = app

    def _pedir(self, funcion, *args):
        if threading.current_thread() is threading.main_thread():
            return funcion(*args)
        listo, caja = threading.Event(), {}

        def correr():
            try:
                caja["r"] = funcion(*args)
            finally:
                listo.set()
        self.app.cola.put(("llamar", correr))
        listo.wait()
        return caja.get("r")

    def si_no(self, texto: str, defecto: bool) -> bool:
        return self._pedir(self.app.dialogo_si_no, texto, defecto)

    def opcion(self, texto: str, opciones: dict[str, str], defecto: str) -> str:
        return self._pedir(self.app.dialogo_opcion, texto, opciones, defecto)

    def texto(self, pregunta: str, defecto: str) -> str | None:
        return self._pedir(self.app.dialogo_texto, pregunta, defecto)


def abrir_en_explorador(ruta: str) -> None:
    if plataforma.ES_WINDOWS:
        os.startfile(ruta)  # type: ignore[attr-defined]
    elif plataforma.ES_MAC:
        subprocess.Popen(["open", ruta])
    else:
        subprocess.Popen(["xdg-open", ruta], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _corto(ruta: str, n: int = 70) -> str:
    casa = os.path.expanduser("~")
    if util.dentro_de(ruta, casa):
        ruta = "~" + ruta[len(casa):]
    return ruta if len(ruta) <= n else "…" + ruta[-(n - 1):]


# --- ventana principal -----------------------------------------------------------------------

class App:
    def __init__(self, raiz: "tk.Tk"):
        self.raiz = raiz
        self.cola: queue.Queue = queue.Queue()
        self.hilo: threading.Thread | None = None
        self.cfg = config.cargar()
        idiomas.activar(idiomas.detectar(self.cfg.get("idioma")))
        if idiomas.ACTUAL != "es":
            from zipeadito_gui import traduccion
            traduccion.instalar()
        EDADES.clear()
        EDADES.update({idiomas.traducir(k): v for k, v in EDADES_BASE.items()})
        self.inv = None
        self.limite = 0.0
        self.estado_git: dict[str, str] = {}
        self.cache_items: list = []
        self.pagina_actual = ""
        util.INTERFAZ = _Puente(self)

        self.tema = tema.Tema(raiz)
        self.L = self.tema.letras
        self._iconos = {n: tema.icono(raiz, n) for n in tema.ICONOS}
        self._iconos_blancos = {n: tema.icono(raiz, n, acento=F["acento_suave"]) for n in tema.ICONOS}
        try:
            self._icono_ventana = tema.icono(raiz, "disco", escala=4)
            raiz.iconphoto(True, self._icono_ventana)
        except tk.TclError:
            pass
        raiz.title(f"Zipeadito {__version__}")
        ancho, alto = min(1280, raiz.winfo_screenwidth() - 40), min(880, raiz.winfo_screenheight() - 80)
        raiz.geometry(f"{max(ancho, 980)}x{max(alto, 660)}")
        raiz.minsize(980, 660)

        self.carpeta = tk.StringVar(value=os.path.expanduser("~"))
        self.simular = tk.BooleanVar(value=True)
        self._tope_ofrecido = False
        self.botones_trabajo: list[ttk.Button] = []
        self._cabecera()
        self._barra_estado()

        cuerpo = ttk.Frame(raiz, style="Escritorio.TFrame", padding=(10, 10, 10, 8))
        cuerpo.pack(fill="both", expand=True)
        self._navegacion(cuerpo)
        panel = ttk.PanedWindow(cuerpo, orient="vertical")
        panel.pack(side="left", fill="both", expand=True, padx=(10, 0))
        self.panel = panel
        self.ventana = tema.Ventana(panel, "ANALIZAR", self.L, relleno=0)
        panel.add(self.ventana, weight=5)
        self.paginas = self.ventana.cuerpo
        self.paginas.rowconfigure(0, weight=1)
        self.paginas.columnconfigure(0, weight=1)
        self._registro(panel)

        self._pags: dict[str, ttk.Frame] = {}
        self._pag_analizar()
        self._pag_liberar()
        self._pag_comprimir()
        self._pag_ordenar()
        self._pag_drive()
        self._pag_ia()
        self._pag_aviso()
        self._pag_programas()
        self._pag_ajustes()
        self.ir("Analizar")
        raiz.after(50, self._atender_cola)
        raiz.after(200, self.actualizar_discos)
        raiz.protocol("WM_DELETE_WINDOW", self.cerrar)

    # --- armazón ---------------------------------------------------------------------------
    def _cabecera(self) -> None:
        cab = tk.Frame(self.raiz, bg=F["cara"], bd=0)
        cab.pack(fill="x")
        tk.Frame(self.raiz, bg=F["linea"], height=1).pack(fill="x")
        tk.Label(cab, image=self._iconos["disco"], bg=F["cara"]).pack(side="left", padx=(12, 6), pady=6)
        tk.Label(cab, text="Zipeadito", font=self.L.marca, bg=F["cara"], fg=F["texto"]).pack(side="left")
        tk.Label(cab, text=f"v{__version__} · liberar espacio sin perder nada", font=self.L.chica, bg=F["cara"],
                 fg=F["texto_2"]).pack(side="left", padx=(8, 0), pady=(6, 0))

        modo = tk.Frame(cab, bg=F["cara"])
        modo.pack(side="right", padx=12)
        ttk.Checkbutton(modo, text="Modo prueba", variable=self.simular,
                        command=self._pintar_modo).pack(side="left")
        self.modo_cartel = tk.Label(modo, font=self.L.etiqueta, padx=8, pady=3, bd=1, relief="solid")
        self.modo_cartel.pack(side="left", padx=(6, 0))

        disco = tk.Frame(cab, bg=F["cara"])
        disco.pack(side="right", padx=18)
        self.cab_texto = tk.Label(disco, text="", font=self.L.etiqueta, bg=F["cara"], fg=F["texto"])
        self.cab_texto.pack(anchor="w")
        self.cab_barra = tema.Medidor(disco, self.L, alto=10, rotulo_tope=False)
        self.cab_barra.configure(width=300)
        self.cab_barra.pack(anchor="w", fill="x", pady=(2, 0))
        self._pintar_modo()

    def _pintar_modo(self) -> None:
        if self.simular.get():
            self.modo_cartel.config(text="▲ NO SE CAMBIA NADA", bg="#F6E2B8", fg=F["texto"])
        else:
            self.modo_cartel.config(text="■ LOS CAMBIOS SON DE VERDAD", bg=F["mal"], fg=F["luz"])

    def _barra_estado(self) -> None:
        barra = tk.Frame(self.raiz, bg=F["cara"])
        barra.pack(side="bottom", fill="x")
        tk.Frame(self.raiz, bg=F["linea"], height=1).pack(side="bottom", fill="x")
        self.actividad = tema.Actividad(barra, ancho=110, alto=12)
        self.actividad.pack(side="left", padx=(12, 8), pady=6)
        self.trabajando = tk.Label(barra, text="", font=self.L.fuerte, bg=F["cara"], fg=F["texto"])
        self.trabajando.pack(side="left")
        self.progreso_txt = tk.Label(barra, text="Listo.", font=self.L.cuerpo, bg=F["cara"], fg=F["texto_2"])
        self.progreso_txt.pack(side="left", padx=10)
        self.cancelar_btn = ttk.Button(barra, text="Cancelar", style="Chico.TButton", command=self.cancelar)
        self.cancelar_btn.state(["disabled"])
        self.cancelar_btn.pack(side="right", padx=10, pady=4)
        self.pausa_btn = ttk.Button(barra, text="Pausar", style="Chico.TButton", command=self.pausar_o_seguir)
        self.pausa_btn.state(["disabled"])
        self.pausa_btn.pack(side="right", pady=4)
        self.ver_log = ttk.Button(barra, text="Ocultar registro", style="Chico.TButton", command=self._alternar_log)
        self.ver_log.pack(side="right", pady=4)

    def _navegacion(self, padre) -> None:
        nav = tema.Ventana(padre, "MENÚ", self.L, relleno=(6, 8))
        nav.pack(side="left", fill="y")
        c = nav.cuerpo
        self._nav: dict[str, tuple] = {}
        ttk.Label(c, text="PASOS", style="Rotulo.TLabel").pack(anchor="w", padx=6, pady=(2, 4))
        for n, (nombre, ico, ayuda) in enumerate(PASOS, 1):
            self._item_nav(c, nombre, ayuda, numero=n, icono=ico)
        ttk.Separator(c).pack(fill="x", pady=10, padx=4)
        ttk.Label(c, text="HERRAMIENTAS", style="Rotulo.TLabel").pack(anchor="w", padx=6, pady=(0, 4))
        for nombre in HERRAMIENTAS:
            self._item_nav(c, nombre)

    def _item_nav(self, padre, nombre: str, ayuda: str = "", numero: int | None = None, icono: str | None = None):
        f = tk.Frame(padre, bg=F["cara"], cursor="hand2")
        f.pack(fill="x", pady=1)
        partes = [f]
        if icono:
            ic = tk.Label(f, image=self._iconos[icono], bg=F["cara"])
            ic.pack(side="left", padx=(6, 6), pady=4)
            partes.append(ic)
        txt = tk.Frame(f, bg=F["cara"])
        txt.pack(side="left", fill="x", padx=(0 if icono else 10, 8), pady=(4 if icono else 3))
        partes.append(txt)
        t1 = tk.Label(txt, text=(f"{numero}. " if numero else "") + idiomas.traducir(nombre), anchor="w", bg=F["cara"], fg=F["texto"],
                      font=self.L.fuerte if numero else self.L.cuerpo)
        t1.pack(anchor="w")
        partes.append(t1)
        t2 = None
        if ayuda:
            t2 = tk.Label(txt, text=ayuda, anchor="w", bg=F["cara"], fg=F["texto_2"], font=self.L.chica)
            t2.pack(anchor="w")
            partes.append(t2)
        for w in partes:
            w.bind("<Button-1>", lambda e, n=nombre: self.ir(n))
        self._nav[nombre] = (f, partes, icono, t1, t2)

    def _registro(self, panel) -> None:
        self.marco_log = tema.Ventana(panel, "REGISTRO", self.L, relleno=0)
        panel.add(self.marco_log, weight=1)
        caja = tk.Frame(self.marco_log.cuerpo, bg=F["consola"])
        caja.pack(fill="both", expand=True)
        barra = ttk.Scrollbar(caja, orient="vertical")
        barra.pack(side="right", fill="y")
        self.log = tk.Text(caja, height=7, wrap="word", font=self.L.consola, bg=F["consola"], fg=F["consola_texto"],
                           insertbackground=F["consola_texto"], bd=0, highlightthickness=0, padx=10, pady=6,
                           yscrollcommand=barra.set, selectbackground=F["acento"])
        barra.config(command=self.log.yview)
        self.log.pack(side="left", fill="both", expand=True)
        self.log.tag_configure("titulo", foreground=F["luz"], font=self.L.etiqueta)
        self.log.tag_configure("gris", foreground=F["consola_gris"])
        self.escribir("Zipeadito listo. Todo lo que pase queda anotado acá.\n", "gris")

    def _alternar_log(self) -> None:
        if str(self.marco_log) in self.panel.panes():
            self.panel.forget(self.marco_log)
            self.ver_log.config(text="Ver registro")
        else:
            self.panel.add(self.marco_log, weight=1)
            self.ver_log.config(text="Ocultar registro")

    # --- utilidades de la ventana -----------------------------------------------------------
    def _pagina(self, nombre: str, ayuda: str = "", desplazable: bool = False) -> ttk.Frame:
        if desplazable:
            pagina, marco = self._desplazable()
        else:
            pagina = marco = ttk.Frame(self.paginas, padding=(18, 14))
        pagina.grid(row=0, column=0, sticky="nsew")
        if ayuda:
            self._envolver(ttk.Label(marco, text=ayuda, style="Gris.TLabel", justify="left"), marco)
            marco.winfo_children()[-1].pack(anchor="w", pady=(0, 10))
        self._pags[nombre] = pagina
        return marco

    def _desplazable(self):
        """Una página con barra de desplazamiento, para pantallas chicas."""
        pagina = ttk.Frame(self.paginas)
        lienzo = tk.Canvas(pagina, highlightthickness=0, bd=0, bg=F["cara"])
        barra = ttk.Scrollbar(pagina, orient="vertical", command=lienzo.yview)
        lienzo.configure(yscrollcommand=barra.set)
        barra.pack(side="right", fill="y")
        lienzo.pack(side="left", fill="both", expand=True)
        marco = ttk.Frame(lienzo, padding=(18, 14))
        ventana = lienzo.create_window(0, 0, window=marco, anchor="nw")
        marco.bind("<Configure>", lambda e: lienzo.configure(scrollregion=lienzo.bbox("all")))
        lienzo.bind("<Configure>", lambda e: lienzo.itemconfigure(ventana, width=e.width))

        def rueda(e):
            if lienzo.winfo_height() >= marco.winfo_height():
                return
            num, delta = getattr(e, "num", 0), getattr(e, "delta", 0)
            paso = -1 if num == 4 or delta > 0 else 1
            lienzo.yview_scroll(paso * (3 if abs(delta) >= 120 and not plataforma.ES_MAC else 1), "units")

        def activar(_):
            for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                self.raiz.bind_all(ev, rueda)

        def desactivar(_):
            for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                self.raiz.unbind_all(ev)
        lienzo.bind("<Enter>", activar)
        lienzo.bind("<Leave>", desactivar)
        return pagina, marco

    def ir(self, nombre: str) -> None:
        self._pags[nombre].tkraise()
        self.ventana.poner_titulo(nombre.upper())
        for n, (_f, partes, ico, t1, t2) in self._nav.items():
            activo = n == nombre
            fondo = F["acento"] if activo else F["cara"]
            for w in partes:
                w.configure(bg=fondo)
            t1.configure(fg=F["luz"] if activo else F["texto"])
            if t2 is not None:
                t2.configure(fg=F["acento_suave"] if activo else F["texto_2"])
            if ico:
                partes[1].configure(image=(self._iconos_blancos if activo else self._iconos)[ico])
        self.pagina_actual = nombre
        if nombre == "Programas":
            self.revisar_dependencias()

    def _boton(self, padre, texto, comando, style: str = "TButton", **pack) -> ttk.Button:
        b = ttk.Button(padre, text=texto, command=comando, style=style)
        b.pack(**({"side": "left", "padx": (0, 8), "pady": 4} | pack))
        self.botones_trabajo.append(b)
        return b

    def _seccion(self, padre, titulo: str, pady=(16, 6)) -> None:
        fila = ttk.Frame(padre)
        fila.pack(fill="x", pady=pady)
        ttk.Label(fila, text=titulo.upper(), style="Rotulo.TLabel").pack(side="left")
        ttk.Separator(fila).pack(side="left", fill="x", expand=True, padx=(8, 0), pady=(2, 0))

    def _envolver(self, etiqueta, padre, resta=None):
        """Ajusta el corte de línea de un texto al ancho de su contenedor (en vez de un ancho fijo)."""
        def ajustar(e):
            menos = resta() if callable(resta) else (resta or 30)
            ancho = max(240, e.width - menos)
            if abs(int(str(etiqueta.cget("wraplength") or 0)) - ancho) > 8:
                etiqueta.configure(wraplength=ancho)
        padre.bind("<Configure>", ajustar, add="+")
        etiqueta.configure(wraplength=700)
        return etiqueta

    def escribir(self, texto: str, tag: str | None = None, traducir: bool = True) -> None:
        if traducir:
            texto = idiomas.traducir(texto)
        self.log.insert("end", texto, (tag,) if tag else ())
        self.log.see("end")

    def elegir_carpeta(self) -> None:
        r = filedialog.askdirectory(initialdir=self.carpeta.get() or os.path.expanduser("~"))
        if r:
            self.carpeta.set(r)
            self.actualizar_discos()

    def ruta(self) -> str | None:
        r = os.path.expanduser(self.carpeta.get().strip())
        if not os.path.isdir(r):
            self.avisar(f"No existe la carpeta:\n{r}", "error")
            return None
        return r

    def edad(self) -> str:
        return EDADES.get(self.sin_uso.get(), self.cfg["sin_uso"])

    def _atender_cola(self) -> None:
        try:
            while True:
                tipo, dato = self.cola.get_nowait()
                if tipo == "log":
                    self.escribir(dato)
                elif tipo == "log_listo":
                    self.escribir(dato, traducir=False)
                elif tipo == "progreso":
                    self.progreso_txt.config(text=dato)
                elif tipo == "llamar":
                    dato()
        except queue.Empty:
            pass
        self.raiz.after(50, self._atender_cola)

    # --- trabajos en segundo plano ---------------------------------------------------------
    def en_segundo_plano(self, titulo: str, funcion, al_terminar=None) -> None:
        if self.hilo and self.hilo.is_alive():
            self.avisar("Ya hay algo en marcha. Esperá a que termine o detenelo.")
            return
        self.botones_trabajo = [b for b in self.botones_trabajo if b.winfo_exists()]
        for b in self.botones_trabajo:
            b.state(["disabled"])
        util.seguir()
        self.cancelar_btn.state(["!disabled"])
        self.pausa_btn.state(["!disabled"])
        self.pausa_btn.config(text="Pausar")
        titulo = idiomas.traducir(titulo)
        self.titulo_trabajo = f"{titulo[:1].upper()}{titulo[1:]}…"
        self.trabajando.config(text=self.titulo_trabajo)
        self.progreso_txt.config(text="")
        self.actividad.empezar()
        self.escribir(f"\n== {titulo.upper()} · {time.strftime('%H:%M')} ==\n", "titulo")

        def trabajo():
            viejo_out, viejo_err = sys.stdout, sys.stderr
            salida = _Salida(self.cola)
            if idiomas.ACTUAL != "es":  # en español no hace falta juntar los renglones
                salida = idiomas.Traductor(salida)
            sys.stdout = sys.stderr = salida
            resultado = None
            try:
                resultado = funcion()
            except KeyboardInterrupt:
                print("\nCancelado. Lo que estaba a medio hacer se descartó.")
            except Exception as e:  # que un error no cierre la ventana
                print(f"\nError: {e}")
                if os.environ.get("ZIPEADITO_DEBUG"):
                    traceback.print_exc()
            finally:
                try:
                    salida.flush()
                finally:
                    sys.stdout, sys.stderr = viejo_out, viejo_err
                self.cola.put(("llamar", lambda: self._terminado(al_terminar, resultado)))
        self.hilo = threading.Thread(target=trabajo, daemon=True)
        self.hilo.start()

    def _terminado(self, al_terminar, resultado) -> None:
        self.botones_trabajo = [b for b in self.botones_trabajo if b.winfo_exists()]
        for b in self.botones_trabajo:
            b.state(["!disabled"])
        util.seguir()  # por si se canceló estando en pausa
        self.cancelar_btn.state(["disabled"])
        self.pausa_btn.state(["disabled"])
        self.pausa_btn.config(text="Pausar")
        self.trabajando.config(text="")
        self.progreso_txt.config(text="Listo.")
        self.actividad.parar()
        if al_terminar:
            al_terminar(resultado)
        self.actualizar_discos()

    def _avance(self, ruta: str, archivos: int, bytes_: int) -> None:
        """Lo llama el escaneo desde el hilo de trabajo: solo encola el texto."""
        cuenta = f"{archivos:,}".replace(",", ".")
        self.cola.put(("progreso", f"{_corto(ruta, 60)} · {cuenta} archivos · {humano(bytes_)}"))

    def _escaner(self, umbral: str | None = None) -> Escaner:
        cfg = self.cfg
        return Escaner(umbral_grande=util.parse_tamano(umbral or cfg["grande"]), incluir_ocultas=cfg["incluir_ocultas"],
                       excluir=cfg["excluir"], progreso=False, al_avanzar=self._avance)

    def cli(self, titulo: str, argv: list[str], al_terminar=None) -> None:
        from zipeadito import cli
        self.en_segundo_plano(titulo, lambda: cli.main(argv), al_terminar)

    def con_simular(self, argv: list[str]) -> list[str]:
        return argv + (["--simular"] if self.simular.get() else [])

    def pausar_o_seguir(self) -> None:
        if not (self.hilo and self.hilo.is_alive()):
            return
        if util.en_pausa():
            util.seguir()
            self.pausa_btn.config(text="Pausar")
            self.trabajando.config(text=self.titulo_trabajo)
            self.actividad.empezar()
            self.escribir("\nSigue.\n")
        else:
            util.pausar()
            self.pausa_btn.config(text="Seguir")
            self.trabajando.config(text="En pausa")
            self.actividad.parar()
            self.escribir("\nEn pausa. No se pierde nada: tocá «Seguir» para continuar donde quedó.\n")

    def cancelar(self, preguntar: bool = True) -> None:
        if not (self.hilo and self.hilo.is_alive()):
            return
        if preguntar:
            estaba = util.en_pausa()
            if not estaba:
                util.pausar()  # que no avance mientras pregunto
            seguro = self.dialogo_si_no("¿Cancelar el trabajo? Lo que esté a medio hacer se descarta. "
                                        "Si solo querés frenarlo un rato, usá «Pausar».", False)
            if not seguro:
                if not estaba:
                    util.seguir()
                return
            if not (self.hilo and self.hilo.is_alive()):
                return
        # Lanza KeyboardInterrupt dentro del trabajo, igual que Ctrl+C en la terminal.
        ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(self.hilo.ident),
                                                   ctypes.py_object(KeyboardInterrupt))
        util.matar_procesos()
        util.seguir()
        self.escribir("\nCancelando (corta el programa que esté corriendo y descarta lo incompleto)…\n")

    def cerrar(self) -> None:
        if self.hilo and self.hilo.is_alive():
            if not self.dialogo_si_no("Hay un trabajo en marcha. ¿Cerrar igual? "
                                      "Lo que esté a medio comprimir se descarta.", False):
                return
        self.raiz.destroy()

    # --- diálogos retro (los llama util.Preguntas a través del puente) ----------------------
    def _dialogo(self, titulo: str, tipo: str = "pregunta"):
        v = tk.Toplevel(self.raiz, bg=F["linea"])
        v.title(titulo)
        v.transient(self.raiz)
        v.resizable(False, False)
        marco = ttk.Frame(v, padding=(18, 16, 18, 14))
        marco.pack(fill="both", expand=True, padx=1, pady=1)
        icono = tk.Canvas(marco, width=36, height=36, bg=F["cara"], highlightthickness=0)
        icono.grid(row=0, column=0, sticky="n", padx=(0, 14))
        color = {"error": F["mal"], "cuidado": F["cuidado"]}.get(tipo, F["acento"])
        letra = {"error": "!", "cuidado": "!", "info": "i"}.get(tipo, "?")
        icono.create_rectangle(3, 3, 33, 33, fill=F["luz"], outline=F["linea"])
        icono.create_rectangle(6, 6, 30, 30, fill=color, outline="")
        icono.create_text(18, 18, text=letra, fill=F["luz"], font=self.L.titulo)
        return v, marco

    def _centrar_y_esperar(self, v) -> None:
        v.update_idletasks()
        x = self.raiz.winfo_rootx() + (self.raiz.winfo_width() - v.winfo_reqwidth()) // 2
        y = self.raiz.winfo_rooty() + (self.raiz.winfo_height() - v.winfo_reqheight()) // 3
        v.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        try:
            v.grab_set()
        except tk.TclError:
            pass
        self.raiz.wait_window(v)

    def dialogo_opcion(self, texto: str, opciones: dict[str, str], defecto: str) -> str:
        peligro = any(p in texto.lower() for p in ("borr", "seguro", "no se puede", "para siempre",
                                                    "delet", "sure", "can't be undone", "forever"))
        v, marco = self._dialogo("Zipeadito", "cuidado" if peligro else "pregunta")
        elegido = tk.StringVar(value=defecto)
        ttk.Label(marco, text=texto, wraplength=520, justify="left",
                  style="Sub.TLabel" if len(texto) < 90 else "TLabel").grid(row=0, column=1, sticky="w")
        fila = ttk.Frame(marco)
        fila.grid(row=1, column=0, columnspan=2, sticky="e", pady=(16, 0))
        for tecla, etiqueta in opciones.items():
            b = ttk.Button(fila, text=etiqueta[:1].upper() + etiqueta[1:],
                           style="Primario.TButton" if tecla == defecto else "TButton",
                           command=lambda t=tecla: (elegido.set(t), v.destroy()))
            b.pack(side="left", padx=(8, 0))
            if tecla == defecto:
                b.focus_set()
                v.bind("<Return>", lambda e, t=tecla: (elegido.set(t), v.destroy()))
        v.bind("<Escape>", lambda e: v.destroy())
        v.protocol("WM_DELETE_WINDOW", v.destroy)  # cerrar = la opción por defecto
        self._centrar_y_esperar(v)
        return elegido.get()

    def dialogo_si_no(self, texto: str, defecto: bool) -> bool:
        return self.dialogo_opcion(texto, {"s": "sí", "n": "no"}, "s" if defecto else "n") == "s"

    def dialogo_texto(self, pregunta: str, defecto: str) -> str | None:
        v, marco = self._dialogo("Zipeadito")
        ttk.Label(marco, text=pregunta, wraplength=420, justify="left").grid(row=0, column=1, sticky="w")
        valor = tk.StringVar(value=defecto)
        campo = ttk.Entry(marco, textvariable=valor, width=36)
        campo.grid(row=1, column=1, sticky="we", pady=(8, 0))
        campo.focus_set()
        campo.select_range(0, "end")
        caja = {"r": None}
        fila = ttk.Frame(marco)
        fila.grid(row=2, column=0, columnspan=2, sticky="e", pady=(14, 0))
        ttk.Button(fila, text="Cancelar", command=v.destroy).pack(side="left", padx=(8, 0))
        ttk.Button(fila, text="Aceptar", style="Primario.TButton",
                   command=lambda: (caja.update(r=valor.get()), v.destroy())).pack(side="left", padx=(8, 0))
        v.bind("<Return>", lambda e: (caja.update(r=valor.get()), v.destroy()))
        v.bind("<Escape>", lambda e: v.destroy())
        self._centrar_y_esperar(v)
        return caja["r"]

    def dialogo_largo(self, titulo: str, texto: str, pregunta: str) -> bool:
        v, marco = self._dialogo(titulo, "cuidado")
        ttk.Label(marco, text=pregunta, style="Sub.TLabel").grid(row=0, column=1, sticky="w")
        caja = tk.Text(marco, width=90, height=min(22, max(6, texto.count("\n") + 2)), font=self.L.consola,
                       bg=F["campo"], fg=F["texto"], bd=1, relief="sunken", wrap="word", padx=8, pady=6)
        caja.insert("1.0", idiomas.traducir(texto))
        caja.config(state="disabled")
        caja.grid(row=1, column=0, columnspan=2, sticky="nsew", pady=(10, 0))
        r = tk.BooleanVar(value=False)
        fila = ttk.Frame(marco)
        fila.grid(row=2, column=0, columnspan=2, sticky="e", pady=(14, 0))
        ttk.Button(fila, text="No", command=v.destroy).pack(side="left", padx=(8, 0))
        ttk.Button(fila, text="Sí", style="Primario.TButton",
                   command=lambda: (r.set(True), v.destroy())).pack(side="left", padx=(8, 0))
        v.bind("<Escape>", lambda e: v.destroy())
        self._centrar_y_esperar(v)
        return r.get()

    def avisar(self, texto: str, tipo: str = "info") -> None:
        v, marco = self._dialogo("Zipeadito", tipo)
        ttk.Label(marco, text=texto, wraplength=460, justify="left").grid(row=0, column=1, sticky="w")
        b = ttk.Button(marco, text="Entendido", style="Primario.TButton", command=v.destroy)
        b.grid(row=1, column=0, columnspan=2, sticky="e", pady=(16, 0))
        b.focus_set()
        v.bind("<Return>", lambda e: v.destroy())
        v.bind("<Escape>", lambda e: v.destroy())
        self._centrar_y_esperar(v)

    # --- 1. Analizar -----------------------------------------------------------------------
    def _pag_analizar(self) -> None:
        f = self._pagina("Analizar", desplazable=True)
        arriba = ttk.Frame(f, style="Panel.TFrame", padding=12)
        arriba.pack(fill="x")
        ttk.Label(arriba, text="Carpeta a revisar", style="Fuerte.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Entry(arriba, textvariable=self.carpeta).grid(row=0, column=1, columnspan=2, sticky="we", padx=8)
        ttk.Button(arriba, text="Elegir…", command=self.elegir_carpeta).grid(row=0, column=3)
        b = ttk.Button(arriba, text="Analizar", style="Primario.TButton", command=self.calcular)
        b.grid(row=0, column=4, padx=(8, 0))
        self.botones_trabajo.append(b)
        ttk.Label(arriba, text="Sin usar si no cambió en", style="Gris.TLabel").grid(row=1, column=0, sticky="w",
                                                                                      pady=(8, 0))
        etiquetas = list(EDADES)
        actual = next((k for k, v in EDADES.items() if v == self.cfg["sin_uso"]), None)
        if actual is None:
            actual = idiomas.traducir(edad_texto(self.cfg["sin_uso"]))
            EDADES[actual] = self.cfg["sin_uso"]
            etiquetas.append(actual)
        self.sin_uso = ttk.Combobox(arriba, values=etiquetas, width=9, state="readonly")
        self.sin_uso.set(actual)
        self.sin_uso.grid(row=1, column=1, sticky="w", padx=8, pady=(8, 0))
        ttk.Label(arriba, text="Analizar no cambia nada: solo mide.", style="Chica.TLabel").grid(
            row=1, column=2, columnspan=3, sticky="e", pady=(8, 0))
        arriba.columnconfigure(2, weight=1)

        self._seccion(f, "Tus discos")
        self.marco_discos = ttk.Frame(f)
        self.marco_discos.pack(fill="x")

        self._seccion(f, "Qué podés liberar")
        self.lib = ttk.Frame(f, style="Panel.TFrame", padding=12)
        self.lib.pack(fill="x")
        self.lib_heroe = ttk.Label(self.lib, text="—", style="Heroe.TLabel")
        self.lib_heroe.grid(row=0, column=0, sticky="w")
        self.lib_total = ttk.Label(self.lib, text="Tocá «Analizar»: reviso la carpeta sin tocar nada y te muestro, "
                                   "en orden, todo lo que podés recuperar.", style="Gris.TLabel", justify="left")
        self._envolver(self.lib_total, self.lib, resta=lambda: self.lib_heroe.winfo_width() + 60)
        self.lib_total.grid(row=0, column=1, sticky="w", padx=14)
        self.lib_filas = ttk.Frame(self.lib)
        self.lib_filas.grid(row=1, column=0, columnspan=2, sticky="we", pady=(8, 0))
        self.lib.columnconfigure(1, weight=1)

        fila = ttk.Frame(f)
        fila.pack(fill="x", pady=(10, 0))
        self._boton(fila, "Hacerlo todo con el asistente", self.asistente)
        ttk.Label(fila, text="Recorre los pasos en orden y te pregunta antes de cada cambio.",
                  style="Gris.TLabel").pack(side="left")

        self._seccion(f, "Cómo está todo")
        self.estado_filas = ttk.Frame(f)
        self.estado_filas.pack(fill="x")
        self.actualizar_estado()

    def actualizar_discos(self) -> None:
        tope = float(self.cfg["vigilar"]["tope"])
        rutas = list(self.cfg["vigilar"]["rutas"]) + [self.carpeta.get()]
        for w in self.marco_discos.winfo_children():
            w.destroy()
        primero = True
        alguno_pasado = False
        for r in aviso.discos(rutas):
            try:
                usado, total, pct = aviso.uso(r)
            except OSError:
                continue
            libre = total - usado
            est = estado_uso(pct, tope)
            simbolo, palabra = ESTADO[est]
            if primero:  # la cabecera muestra el primer disco (el del sistema)
                self.cab_texto.config(text=f"{simbolo} DISCO {r} · {pct:.0f}% · {humano(libre)} LIBRES")
                self.cab_barra.mostrar(pct, tope)
                primero = False
            t = ttk.Frame(self.marco_discos, style="Panel.TFrame", padding=12)
            t.pack(fill="x", pady=(0, 6))
            ttk.Label(t, text=f"{pct:.0f}%", style="Heroe.TLabel", width=4).grid(row=0, column=0, rowspan=3, sticky="w")
            ttk.Label(t, text=f"Disco {r}", style="Sub.TLabel").grid(row=0, column=1, sticky="w")
            ttk.Label(t, text=f"{humano(usado)} usados de {humano(total)} · {humano(libre)} libres",
                      style="Gris.TLabel").grid(row=0, column=2, sticky="e")
            m = tema.Medidor(t, self.L, alto=22)
            m.grid(row=1, column=1, columnspan=2, sticky="we", pady=(6, 2))
            m.mostrar(pct, tope)
            limite = total * tope / 100
            if usado >= limite:
                texto = f"{simbolo} Pasaste tu tope del {tope:g}%. Liberá {humano(usado - limite)} para volver a estar debajo."
                alguno_pasado = True
            else:
                texto = f"{simbolo} Te quedan {humano(limite - usado)} antes de llegar a tu tope del {tope:g}%."
            ttk.Label(t, text=texto, style={"bien": "Bien", "cuidado": "Cuidado", "mal": "Mal"}[est] + ".TLabel").grid(
                row=2, column=1, columnspan=2, sticky="w")
            if usado >= limite and self.cfg["vigilar"].get("ofrecer_comprimir", True):
                ttk.Button(t, text="Ver qué comprimir", command=self.comprimir_por_tope).grid(
                    row=2, column=2, sticky="e")
            t.columnconfigure(1, weight=1)
        if alguno_pasado and self.cfg["vigilar"].get("ofrecer_comprimir", True) and not self._tope_ofrecido:
            self._tope_ofrecido = True  # una vez por sesión, para no insistir
            self.raiz.after(400, lambda: self.comprimir_por_tope(desde_inicio=True))

    def comprimir_por_tope(self, desde_inicio: bool = False) -> None:
        """Al pasar el tope ofrece comprimir proyectos sin uso. Nunca comprime sin preguntar."""
        if self.hilo and self.hilo.is_alive():
            if desde_inicio:
                self._tope_ofrecido = False  # lo vuelvo a ofrecer cuando termine lo que está corriendo
            else:
                self.avisar("Hay un trabajo en marcha. Cuando termine, probá de nuevo.")
            return
        donde = os.path.expanduser(self.cfg["vigilar"].get("buscar_en") or "~")
        prueba = (" Está activado el modo prueba: te muestro qué haría, sin comprimir nada."
                  if self.simular.get() else "")
        if not self.dialogo_si_no(f"El disco pasó tu tope del {float(self.cfg['vigilar']['tope']):g}%. "
                                  f"¿Te muestro los proyectos sin uso en {donde} que podrías comprimir? "
                                  f"Te pregunto por cada uno antes de tocar nada.{prueba}", False):
            return
        self.cli("comprimir al pasar el tope", self.con_simular(["comprimir", donde]),
                 lambda _: self.cargar_archivados())

    def actualizar_estado(self) -> None:
        for w in self.estado_filas.winfo_children():
            w.destroy()
        icfg = self.cfg["ia"]
        faltan = dependencias.faltan()
        base = [r for r in faltan if r.grupo == "base"]
        remoto = self.cfg["drive"]["remoto"]
        ia_lista = ia.disponible() and icfg["proveedor"] not in ("", "ninguno")
        filas = [
            ("Google Drive", f"conectado como «{remoto}», carpeta {self.cfg['drive']['carpeta']}" if remoto
             else "sin conectar (opcional)", "bien" if remoto else "apagado", "Google Drive"),
            ("IA", ("no instalada: todo funciona igual sin IA" if not ia.disponible() else
                    "apagada (opcional)" if not ia_lista else
                    f"{icfg['proveedor']} · {icfg['modelo'] or ia.MODELOS_DEFECTO.get(icfg['proveedor'], '')}"),
             "bien" if ia_lista else "apagado", "IA"),
            ("Aviso de disco", ("activado" if aviso.instalado() else "desactivado")
             + f", tope {self.cfg['vigilar']['tope']}%", "bien" if aviso.instalado() else "apagado", "Aviso de disco"),
            ("Programas", ("tenés todo lo necesario" if not base else "faltan " + ", ".join(r.nombre for r in base))
             + (f" · {len(faltan) - len(base)} opcionales sin instalar" if len(faltan) > len(base) else ""),
             "bien" if not base else "mal", "Programas"),
        ]
        for n, (nombre, texto, est, pagina) in enumerate(filas):
            simbolo = {"bien": "●", "apagado": "○", "mal": "■"}[est]
            ttk.Label(self.estado_filas, text=simbolo,
                      style={"bien": "Bien", "apagado": "Gris", "mal": "Mal"}[est] + ".TLabel").grid(row=n, column=0,
                                                                                                    padx=(4, 8))
            ttk.Label(self.estado_filas, text=nombre, style="Fuerte.TLabel", width=16).grid(row=n, column=1, sticky="w")
            ttk.Label(self.estado_filas, text=texto, style="Gris.TLabel").grid(row=n, column=2, sticky="w", padx=6)
            ttk.Button(self.estado_filas, text="Abrir", style="Chico.TButton",
                       command=lambda p=pagina: self.ir(p)).grid(row=n, column=3, padx=6, pady=2)
        self.estado_filas.columnconfigure(2, weight=1)

    def calcular(self) -> None:
        r = self.ruta()
        if not r:
            return
        edad, esc = self.edad(), self._escaner()

        def trabajo():
            print(f"Revisando {r} (no cambio nada)…")
            inv = esc.escanear(r)
            seg = util.parse_edad(edad)
            limite = time.time() - seg
            deps = limpieza.candidatas(inv, seg)
            inactivos = [p for p in inv.proyectos if p.ultimo_uso <= limite]
            print(f"{len(inv.proyectos)} proyectos, {len(inactivos)} sin cambios hace más de {edad_texto(edad)}.")
            self.cola.put(("progreso", "Estimando cuánto achicaría comprimir los proyectos sin usar…"))
            antes = comprimido = 0
            for p in sorted(inactivos, key=lambda x: -x.propio.bytes)[:40]:
                excl = {d.ruta for d in p.dependencias}
                ent = archivado.listar(p.ruta, excl)
                tam = sum(e.tam for e in ent if e.tipo == "f")
                antes += tam
                comprimido += tam * archivado.estimar_ratio(p.ruta, ent)
            self.cola.put(("progreso", "Midiendo cachés del sistema y de programación…"))
            cach = caches.encontrar()
            git = self._revisar_git(inv)
            print("Listo.")
            return {"inv": inv, "limite": limite, "git": git, "deps": deps, "inactivos": inactivos, "antes": antes,
                    "comprimido": comprimido, "caches": cach, "ruta": r}
        self.en_segundo_plano("analizar", trabajo, self._mostrar_liberable)

    def _revisar_git(self, inv) -> dict:
        git = {}
        for p in inv.proyectos:
            if "git" in p.tipos:
                e = gitinfo.revisar(p.ruta)
                if e is not None and not e.limpio:
                    git[p.ruta] = e.resumen()
        return git

    def _mostrar_liberable(self, res) -> None:
        if not res:
            return
        self._mostrar_inventario((res["inv"], res["limite"], res["git"]))
        self._mostrar_caches(res["caches"])
        for w in self.lib_filas.winfo_children():
            w.destroy()
        inv = res["inv"]
        b_deps = sum(d.medida.bytes for d in res["deps"])
        b_grandes = sum(g.bytes for g in inv.grandes)
        b_cach = sum(t for _, t, _ in res["caches"])
        # Comprimir solo libera si después se borra el original: lo liberado es lo que ocupaba menos el comprimido.
        b_comp = int(max(0, res["antes"] - res["comprimido"]))
        con_aviso = sum(1 for d in res["deps"] if limpieza.avisos(d))
        filas = [
            ("Dependencias de proyectos sin usar", b_deps,
             f"{len(res['deps'])} carpetas (node_modules, .venv, target…) que se vuelven a crear con un comando."
             + (f" {con_aviso} tienen un aviso para leer antes." if con_aviso else ""),
             "Ver y borrar", lambda: (self.ir("Liberar"), self.notebook.select(0), self._elegir_inactivos())),
            ("Comprimir proyectos sin usar y borrar el original", b_comp,
             f"{len(res['inactivos'])} proyectos ocupan {humano(res['antes'])} sin sus dependencias; comprimidos "
             f"quedarían en ~{humano(res['comprimido'])}. Solo se libera espacio si borrás la carpeta original: "
             "te pregunto antes, y recién después de comprobar que el comprimido está entero.",
             "Elegir proyectos", lambda: (self.ir("Comprimir"), self._elegir_inactivos_comp())),
            (f"Archivos de más de {humano(util.parse_tamano(self.cfg['grande']))}", b_grandes,
             f"{len(inv.grandes)} archivos. Para cada uno elegís: dejarlo, papelera, borrarlo o pasarlo a Drive.",
             "Revisar", lambda: (self.ir("Liberar"), self.notebook.select(1))),
            ("Cachés del sistema y de programación", b_cach,
             ", ".join(f"{c.nombre} {humano(t)}" for c, t, _ in res["caches"][:3]) or "nada que valga la pena",
             "Revisar", lambda: (self.ir("Liberar"), self.notebook.select(2))),
        ]
        maximo = max([t for _, t, *_ in filas] + [1])
        for n, (titulo, tam, detalle, boton, accion) in enumerate(filas):
            fila = ttk.Frame(self.lib_filas)
            fila.grid(row=n, column=0, sticky="we", pady=(0, 10))
            ttk.Label(fila, text=humano(tam) if tam else "0 B", style="Numero.TLabel", width=9, anchor="e").grid(
                row=0, column=0, rowspan=2, sticky="ne", padx=(0, 12))
            ttk.Label(fila, text=titulo, style="Fuerte.TLabel").grid(row=0, column=1, sticky="w")
            barra = tk.Canvas(fila, height=6, bg=F["cara"], highlightthickness=0, bd=0)
            barra.grid(row=0, column=2, sticky="we", padx=12)
            barra.bind("<Configure>", lambda e, c=barra, v=tam: (c.delete("all"), c.create_rectangle(
                0, 0, max(2, e.width * v / maximo) if v else 0, 6, fill=F["acento"], outline="")))
            b = ttk.Button(fila, text=boton, command=accion)
            det = ttk.Label(fila, text=detalle, style="Gris.TLabel", justify="left")
            det.grid(row=1, column=1, columnspan=2, sticky="w")
            self._envolver(det, fila, resta=lambda b=b: 150 + b.winfo_reqwidth())
            b.grid(row=0, column=3, rowspan=2, sticky="e")
            if not tam:
                b.state(["disabled"])
            fila.columnconfigure(2, weight=1)
        self.lib_filas.columnconfigure(0, weight=1)
        total = b_deps + b_comp + b_grandes + b_cach
        self.lib_heroe.config(text=f"≈ {humano(total)}")
        try:
            usado, tot, pct = aviso.uso(res["ruta"])
            despues = (usado - total) * 100 / tot
            extra = f" Ese disco pasaría de {pct:.0f}% a ~{max(despues, 0):.0f}%."
        except (OSError, ZeroDivisionError):
            extra = ""
        self.lib_total.config(text=f"Es lo que podrías recuperar en {_corto(res['ruta'], 40)} si hacés todo lo de abajo."
                              f"{extra} Nada se borra sin preguntarte.", style="TLabel")

    def asistente(self) -> None:
        r = self.ruta()
        if r:
            self.cli("asistente", self.con_simular(["todo", r]))

    # --- 2. Liberar ------------------------------------------------------------------------
    def _pag_liberar(self) -> None:
        f = self._pagina("Liberar")
        self.notebook = ttk.Notebook(f)
        self.notebook.pack(fill="both", expand=True)
        self._tab_proyectos()
        self._tab_grandes()
        self._tab_caches()
        self._tab_repetidos()
        self._tab_medios()
        self._tab_explorar()
        if pacman.disponible():
            self._tab_paquetes()
        self._tab_historial()

    def _tab(self, titulo: str, ayuda: str) -> ttk.Frame:
        t = ttk.Frame(self.notebook, padding=(12, 10))
        self.notebook.add(t, text=titulo)
        self._envolver(ttk.Label(t, text=ayuda, style="Gris.TLabel", justify="left"), t).pack(anchor="w", pady=(0, 8))
        return t

    def _tab_proyectos(self) -> None:
        t = self._tab("Dependencias", "Cada proyecto con su tamaño, sus dependencias (lo que se recrea con un comando) "
                      "y hace cuánto no lo tocás. Elegí uno o varios (Ctrl o Shift) y borrá sus dependencias. "
                      "Doble clic abre la carpeta.")
        fila = ttk.Frame(t)
        fila.pack(fill="x")
        self._boton(fila, "Volver a analizar", self.escanear)
        self.resumen = ttk.Label(fila, text="Todavía no analizaste ninguna carpeta.", style="Gris.TLabel")
        self.resumen.pack(side="left", padx=8)
        marco, self.arbol = tema.lista(t, [("p", "Proyecto", 230, "w"), ("estado", "Estado", 90, "center"),
                                           ("tamano", "Tamaño", 80, "e"), ("deps", "Dependencias", 100, "e"),
                                           ("cambio", "Último cambio", 110, "center"), ("aviso", "Antes de borrar", 180, "w")])
        marco.pack(fill="both", expand=True, pady=8)
        self.arbol.bind("<Double-1>", lambda e: self._abrir_seleccion(self.arbol))
        acc = ttk.Frame(t)
        acc.pack(fill="x")
        ttk.Button(acc, text="Elegir los sin usar", command=self._elegir_inactivos).pack(side="left", padx=(0, 8))
        self._boton(acc, "Borrar dependencias de los elegidos", self.limpiar_elegidos, style="Peligro.TButton")
        ttk.Button(acc, text="Abrir carpeta", command=lambda: self._abrir_seleccion(self.arbol)).pack(side="left")

    def _tab_grandes(self) -> None:
        t = self._tab("Archivos grandes", "Los archivos más pesados de la carpeta. Elegí uno o varios y decidí: "
                      "papelera (se puede recuperar, pero no libera espacio hasta vaciarla), borrar para siempre o "
                      "subir a Drive y borrar la copia de acá.")
        fila = ttk.Frame(t)
        fila.pack(fill="x")
        ttk.Label(fila, text="Desde").pack(side="left")
        self.umbral = ttk.Combobox(fila, values=["100M", "500M", "1G", "5G"], width=6)
        self.umbral.set(self.cfg["grande"])
        self.umbral.pack(side="left", padx=6)
        self._boton(fila, "Buscar", lambda: self.escanear(self.umbral.get()))
        self.grandes_resumen = ttk.Label(fila, text="", style="Gris.TLabel")
        self.grandes_resumen.pack(side="left", padx=8)
        marco, self.grandes = tema.lista(t, [("n", "Archivo", 220, "w"), ("carpeta", "Carpeta", 250, "w"),
                                             ("tam", "Tamaño", 90, "e"), ("mod", "Modificado", 110, "center"),
                                             ("abierto", "Abierto", 110, "center")])
        marco.pack(fill="both", expand=True, pady=8)
        self.grandes.bind("<Double-1>", lambda e: self._abrir_seleccion(self.grandes, carpeta=True))
        acc = ttk.Frame(t)
        acc.pack(fill="x")
        self._boton(acc, "Mandar a la papelera", lambda: self.accion_grandes("papelera"))
        self._boton(acc, "Subir a Drive y borrar de acá", lambda: self.accion_grandes("drive"))
        self._boton(acc, "Borrar para siempre", lambda: self.accion_grandes("borrar"), style="Peligro.TButton")
        ttk.Button(acc, text="Abrir carpeta",
                   command=lambda: self._abrir_seleccion(self.grandes, carpeta=True)).pack(side="left")

    def _tab_caches(self) -> None:
        t = self._tab("Cachés", {"Linux": "pacman, AUR, journal, npm, pip, cargo, Docker… Se vuelven a crear solas. "
                                 "Las de pacman y journal piden tu contraseña en una ventanita del sistema.",
                                 "Windows": "Temporales, Papelera de reciclaje, npm, pip, cargo, Gradle, Docker… "
                                 "Se vuelven a crear solas.",
                                 "macOS": "Homebrew, Xcode, CocoaPods, Papelera, npm, pip, cargo, Docker… "
                                 "Se vuelven a crear solas."}[plataforma.NOMBRE_SO])
        fila = ttk.Frame(t)
        fila.pack(fill="x")
        self._boton(fila, "Medir", self.medir_caches)
        self.caches_resumen = ttk.Label(fila, text="", style="Gris.TLabel")
        self.caches_resumen.pack(side="left", padx=8)
        marco, self.arbol_caches = tema.lista(t, [("n", "Caché", 230, "w"), ("tam", "Tamaño", 90, "e"),
                                                  ("como", "Cómo se limpia", 220, "w"),
                                                  ("nota", "Qué tener en cuenta", 240, "w")])
        marco.pack(fill="both", expand=True, pady=8)
        acc = ttk.Frame(t)
        acc.pack(fill="x")
        self._boton(acc, "Limpiar las elegidas", self.limpiar_caches, style="Peligro.TButton")

    def _tab_repetidos(self) -> None:
        t = self._tab("Repetidos", "Busca archivos idénticos (mismo contenido, no solo el mismo nombre). Por cada "
                      "grupo elegís cuál dejar, o convertirlos en enlaces duros: siguen estando en todos lados pero "
                      "ocupan una sola vez. Nunca entra a node_modules ni a otras dependencias.")
        fila = ttk.Frame(t)
        fila.pack(fill="x")
        ttk.Label(fila, text="Desde").pack(side="left")
        self.min_dup = ttk.Combobox(fila, values=["100K", "1M", "10M", "100M"], width=6)
        self.min_dup.set("1M")
        self.min_dup.pack(side="left", padx=6)
        self._boton(fila, "Buscar", lambda: self._cli_ruta("repetidos", ["duplicados", "{r}", "--min", self.min_dup.get()]))
        ttk.Label(t, text="Las preguntas aparecen en ventanitas y lo que pasa queda en el registro de abajo.",
                  style="Chica.TLabel").pack(anchor="w", pady=8)

    def _tab_medios(self) -> None:
        t = self._tab("Fotos y videos", "Achica fotos grandes, pasa videos a H.265 y audio WAV a FLAC. Fotos y "
                      "videos pierden algo de calidad (el audio no): te pregunto por carpeta antes de cambiar nada "
                      "y solo reemplaza si ahorra de verdad.")
        fila = ttk.Frame(t)
        fila.pack(fill="x")
        self.m_img, self.m_vid, self.m_aud, self.m_conv = (tk.BooleanVar(value=True), tk.BooleanVar(),
                                                           tk.BooleanVar(), tk.BooleanVar())
        for texto, var in (("Fotos", self.m_img), ("Videos", self.m_vid), ("Audio WAV", self.m_aud),
                           ("Permitir cambiar de formato (BMP/TIFF → PNG)", self.m_conv)):
            ttk.Checkbutton(fila, text=texto, variable=var).pack(side="left", padx=(0, 12))
        fila = ttk.Frame(t)
        fila.pack(fill="x", pady=8)
        self._boton(fila, "Revisar", self.medios)

    # --- Explorar disco, Paquetes e Historial ----------------------------------------------
    def _luego(self, funcion) -> None:
        """Corre `funcion` un instante después: así el trabajo que acaba de terminar ya liberó el hilo."""
        self.raiz.after(100, funcion)

    def _tab_explorar(self) -> None:
        t = self._tab("Explorar disco", "Mirá qué ocupa más lugar, carpeta por carpeta. Doble clic entra a una carpeta. "
                      "Elegí uno o varios y mandalos a la papelera (no libera espacio hasta vaciarla) o borralos para "
                      "siempre. Lo que usa un programa te lo pregunto aparte.")
        self.exp_actual = os.path.expanduser("~")
        self.exp_datos: dict[str, tuple[int, bool]] = {}
        self.exp_var = tk.StringVar(value=self.exp_actual)
        fila = ttk.Frame(t)
        fila.pack(fill="x")
        self._boton(fila, "Elegir carpeta", self.exp_elegir)
        self._boton(fila, "Subir", self.exp_subir)
        self._boton(fila, "~/.cache", lambda: self.exp_ir(os.path.join(os.path.expanduser("~"), ".cache")))
        ttk.Label(fila, textvariable=self.exp_var, style="Gris.TLabel").pack(side="left", padx=8)
        marco, self.exp_arbol = tema.lista(t, [("n", "Nombre", 380, "w"), ("tam", "Tamaño", 100, "e"),
                                               ("pct", "%", 60, "e")])
        marco.pack(fill="both", expand=True, pady=8)
        self.exp_arbol.bind("<Double-1>", lambda e: self.exp_entrar())
        acc = ttk.Frame(t)
        acc.pack(fill="x")
        self._boton(acc, "A la papelera", lambda: self.exp_borrar(False))
        self._boton(acc, "Borrar para siempre", lambda: self.exp_borrar(True), style="Peligro.TButton")
        self._boton(acc, "Actualizar", lambda: self.exp_ir(self.exp_actual))
        self._cargar_al_abrir(t, lambda: self.exp_ir(self.exp_actual), "Explorar disco")

    def _cargar_al_abrir(self, pestana, cargar, titulo: str) -> None:
        """Carga la pestaña la primera vez que se muestra (no al abrir la ventana)."""
        hecho = []

        def cambio(_e=None):
            if not hecho and self.notebook.tab(self.notebook.select(), "text") == titulo:
                hecho.append(1)
                cargar()
        self.notebook.bind("<<NotebookTabChanged>>", cambio, add="+")

    def exp_elegir(self) -> None:
        r = filedialog.askdirectory(initialdir=self.exp_actual)
        if r:
            self.exp_ir(r)

    def exp_subir(self) -> None:
        arriba = os.path.dirname(self.exp_actual.rstrip(os.sep)) or self.exp_actual
        self.exp_ir(arriba)

    def exp_entrar(self) -> None:
        for iid in self.exp_arbol.selection()[:1]:
            if self.exp_datos.get(iid, (0, False))[1] and not os.path.islink(iid):
                self.exp_ir(iid)

    def exp_ir(self, carpeta: str) -> None:
        carpeta = os.path.abspath(os.path.expanduser(carpeta))
        self.exp_actual = carpeta
        self.exp_var.set(carpeta)
        self.en_segundo_plano("medir la carpeta", lambda: (carpeta, explorar.listar(carpeta, None)),
                              self._mostrar_explorar)

    def _mostrar_explorar(self, res) -> None:
        if not res or res[0] != self.exp_actual:
            return
        filas = res[1]
        total = sum(f[0] for f in filas) or 1
        self.exp_arbol.delete(*self.exp_arbol.get_children())
        self.exp_datos = {}
        for tam, ruta, es_dir in filas[:500]:
            self.exp_datos[ruta] = (tam, es_dir)
            self.exp_arbol.insert("", "end", iid=ruta, text=os.path.basename(ruta) + ("/" if es_dir else ""),
                                  values=(humano(tam), f"{tam * 100 / total:.0f}%"))
        tema.rayar(self.exp_arbol)
        self.exp_var.set(f"{self.exp_actual}  ({humano(sum(f[0] for f in filas))})")

    def exp_borrar(self, definitivo: bool) -> None:
        rutas = [r for r in self.exp_arbol.selection() if r in self.exp_datos]
        if not rutas:
            self.avisar("Elegí uno o más elementos de la lista.")
            return
        total = sum(self.exp_datos[r][0] for r in rutas)
        nombres = "\n".join(f"• {os.path.basename(r)} ({humano(self.exp_datos[r][0])})" for r in rutas[:12])
        nombres += f"\n… y {len(rutas) - 12} más" if len(rutas) > 12 else ""
        if self.simular.get():
            verbo = "borraría para siempre" if definitivo else "mandaría a la papelera"
            self.avisar(f"Modo prueba: {verbo} {len(rutas)} elementos ({humano(total)}).\n\n{nombres}\n\n"
                        "Desmarcá «Modo prueba» arriba para hacerlo de verdad.")
            return
        if definitivo:
            pregunta = f"¿Borro para siempre {len(rutas)} elementos ({humano(total)})?\n\n{nombres}\n\nNo se pueden recuperar."
        else:
            pregunta = (f"¿Mando {len(rutas)} elementos ({humano(total)}) a la papelera?\n\n{nombres}\n\n"
                        "Se pueden recuperar, pero el espacio se libera recién cuando vacíes la papelera.")
        if not self.dialogo_si_no(pregunta, False):
            return
        if definitivo and not self.dialogo_si_no(f"Última confirmación: se borran {humano(total)} y no hay vuelta "
                                                 "atrás. ¿Seguro?", False):
            return

        def trabajo():
            liberado, movido = explorar.borrar_seleccion(rutas, _YaConfirmado(), definitivo)
            if definitivo and liberado:
                print(f"Liberado: {humano(liberado)}")
            elif movido:
                print(f"Movido a la papelera: {humano(movido)} (sigue ocupando espacio hasta que la vacíes)")
        self.en_segundo_plano("borrar para siempre" if definitivo else "mandar a la papelera", trabajo,
                              lambda _: self._luego(lambda: self.exp_ir(self.exp_actual)))

    def _tab_paquetes(self) -> None:
        t = self._tab("Paquetes", "Los paquetes de pacman instalados, del más pesado al más liviano. Elegí los que ya "
                      "no uses y desinstalalos (pacman -Rns): antes te muestro todo lo que se iría, y la contraseña "
                      "se pide en una ventanita del sistema.")
        self.paq_datos: list = []
        self.paq_explicitos = tk.BooleanVar(value=False)
        fila = ttk.Frame(t)
        fila.pack(fill="x")
        self._boton(fila, "Actualizar", self.paq_cargar)
        ttk.Checkbutton(fila, text="Solo explícitos", variable=self.paq_explicitos,
                        command=self._mostrar_paquetes).pack(side="left", padx=8)
        marco, self.paq_arbol = tema.lista(t, [("n", "Paquete", 300, "w"), ("tam", "Tamaño", 100, "e"),
                                               ("tipo", "Tipo", 120, "center")])
        marco.pack(fill="both", expand=True, pady=8)
        self.paq_aviso = ttk.Label(t, text="", style="Gris.TLabel", justify="left")
        self._envolver(self.paq_aviso, t).pack(anchor="w", pady=(0, 6))
        acc = ttk.Frame(t)
        acc.pack(fill="x")
        self._boton(acc, "Desinstalar", self.paq_desinstalar, style="Peligro.TButton")
        self._cargar_al_abrir(t, self.paq_cargar, "Paquetes")

    def paq_cargar(self) -> None:
        self.en_segundo_plano("leer los paquetes", lambda: (pacman.listar(), pacman.pacnew()), self._paquetes_listos)

    def _paquetes_listos(self, res) -> None:
        if res is None:
            return
        self.paq_datos, avisos = res
        self._mostrar_paquetes()
        self.paq_aviso.config(text=("Hay configuraciones nuevas sin aplicar (.pacnew/.pacsave):\n" +
                                    "\n".join(avisos[:10])) if avisos else "")

    def _mostrar_paquetes(self) -> None:
        self.paq_arbol.delete(*self.paq_arbol.get_children())
        filas = [f for f in self.paq_datos if f[2] or not self.paq_explicitos.get()][:200]
        for nombre, tam, explicito, aur in filas:
            self.paq_arbol.insert("", "end", iid=nombre, text=nombre,
                                  values=(humano(tam), "AUR" if aur else "explícito" if explicito else "dependencia"))
        tema.rayar(self.paq_arbol)

    def paq_desinstalar(self) -> None:
        nombres = list(self.paq_arbol.selection())
        if not nombres:
            self.avisar("Elegí uno o más paquetes de la lista.")
            return

        def trabajo():
            try:
                return pacman.que_se_borraria(nombres)
            except OSError as e:
                return str(e)
        self.en_segundo_plano("ver qué se desinstalaría", trabajo, lambda r: self._confirmar_desinstalar(nombres, r))

    def _confirmar_desinstalar(self, nombres: list[str], res) -> None:
        if res is None:
            return
        if isinstance(res, str):
            self.avisar(f"No se puede desinstalar: {res}", "cuidado")
            return
        if not res:
            self.avisar("pacman no quitaría nada con esa selección.")
            return
        if self.simular.get():
            self.avisar(f"Modo prueba: se desinstalarían {len(res)} paquetes.\n\n" + "\n".join(res[:30]) +
                        (f"\n… y {len(res) - 30} más" if len(res) > 30 else "") +
                        "\n\nDesmarcá «Modo prueba» arriba para hacerlo de verdad.")
            return
        if not self.dialogo_largo("Desinstalar paquetes", "\n".join(res),
                                  f"Se desinstalarían {len(res)} paquetes (los que elegiste y lo que depende de ellos). "
                                  "¿Sigo?"):
            return
        self._luego(lambda: self.en_segundo_plano(
            "desinstalar paquetes", lambda: pacman.desinstalar(nombres, util.Preguntas()),
            lambda _: self._luego(self.paq_cargar)))

    def _tab_historial(self) -> None:
        t = self._tab("Historial", "Lo que Zipeadito borró o movió a la papelera: cuándo, qué, cuánto pesaba y adónde fue. "
                      "Lo más nuevo, arriba.")
        fila = ttk.Frame(t)
        fila.pack(fill="x")
        ttk.Button(fila, text="Actualizar", command=self.hist_actualizar).pack(side="left", padx=(0, 8))
        marco, self.hist_arbol = tema.lista(t, [("f", "Fecha", 130, "w"), ("accion", "Acción", 90, "center"),
                                                ("ruta", "Ruta", 330, "w"), ("tam", "Tamaño", 80, "e"),
                                                ("destino", "Destino", 240, "w")])
        marco.pack(fill="both", expand=True, pady=8)
        self._cargar_al_abrir(t, self.hist_actualizar, "Historial")

    def hist_actualizar(self) -> None:
        self.hist_arbol.delete(*self.hist_arbol.get_children())
        for c in reversed(config.leer_registro()[-500:]):
            c = c + [""] * (5 - len(c))
            tam = humano(int(c[3])) if c[3].isdigit() else ""
            self.hist_arbol.insert("", "end", text=c[0], values=(c[1], c[2], tam, c[4]))
        tema.rayar(self.hist_arbol)

    def escanear(self, umbral: str | None = None) -> None:
        r = self.ruta()
        if not r:
            return
        edad, esc = self.edad(), self._escaner(umbral)  # leer la ventana acá: el hilo de trabajo no la toca

        def trabajo():
            inv = esc.escanear(r)
            limite = time.time() - util.parse_edad(edad)
            git = self._revisar_git(inv)
            print(f"{len(inv.proyectos)} proyectos, {humano(inv.total.bytes)} en total ({inv.segundos:.1f} s).")
            return inv, limite, git
        self.en_segundo_plano("revisar la carpeta", trabajo, self._mostrar_inventario)

    def _mostrar_inventario(self, res) -> None:
        if not res:
            return
        self.inv, limite, self.estado_git = res
        self.limite = limite
        self.arbol.delete(*self.arbol.get_children())
        inactivos = 0
        for p in self.inv.proyectos:
            inactivo = p.ultimo_uso <= limite
            inactivos += inactivo
            avisos = sorted({a.split(" (")[0] for d in p.dependencias for a in limpieza.avisos(d)})
            if p.ruta in self.estado_git:
                avisos.insert(0, "git: " + self.estado_git[p.ruta])
            self.arbol.insert("", "end", iid=p.ruta, text=self._nombre(p.ruta),
                              values=("▲ sin usar" if inactivo else "● en uso", humano(p.total.bytes),
                                      humano(p.bytes_dependencias) if p.dependencias else "—",
                                      hace(p.ultimo_uso), ("⚠ " + "; ".join(avisos)) if avisos else ""),
                              tags=("cuidado",) if inactivo else ())
        tema.rayar(self.arbol)
        deps = limpieza.candidatas(self.inv, util.parse_edad(self.edad()))
        self.resumen.config(text=f"{len(self.inv.proyectos)} proyectos, {inactivos} sin usar · dependencias de los sin "
                                 f"usar: {humano(sum(d.medida.bytes for d in deps))}")
        self._mostrar_grandes()
        self._mostrar_comp()

    def _nombre(self, ruta: str) -> str:
        rel = os.path.relpath(ruta, self.inv.raiz)
        return os.path.basename(ruta) if rel == "." else rel

    def _mostrar_grandes(self) -> None:
        self.grandes.delete(*self.grandes.get_children())
        for g in self.inv.grandes:
            self.grandes.insert("", "end", iid=g.ruta, text=os.path.basename(g.ruta),
                                values=(_corto(os.path.dirname(g.ruta), 50), humano(g.bytes), hace(g.mtime),
                                        hace(g.atime) if self.inv.atime_confiable else "?"))
        tema.rayar(self.grandes)
        self.grandes_resumen.config(text=f"{len(self.inv.grandes)} archivos, "
                                    f"{humano(sum(g.bytes for g in self.inv.grandes))}")

    def _elegidos(self, arbol=None):
        arbol = arbol or self.arbol
        if not self.inv:
            self.avisar("Primero analizá una carpeta.")
            return []
        sel = set(arbol.selection())
        elegidos = [p for p in self.inv.proyectos if p.ruta in sel]
        if not elegidos:
            self.avisar("Elegí uno o más proyectos de la lista.")
        return elegidos

    def _abrir_seleccion(self, arbol, carpeta: bool = False) -> None:
        for iid in list(arbol.selection())[:5]:
            abrir_en_explorador(os.path.dirname(iid) if carpeta else iid)

    def _elegir_inactivos(self) -> None:
        if self.inv:
            self.arbol.selection_set([p.ruta for p in self.inv.proyectos if p.ultimo_uso <= self.limite])

    def limpiar_elegidos(self) -> None:
        elegidos = self._elegidos()
        if not elegidos:
            return
        deps = [d for p in elegidos for d in p.dependencias]
        inv, simular = self.inv, self.simular.get()
        self.en_segundo_plano("borrar dependencias",
                              lambda: limpieza.limpiar_dependencias(deps, inv, util.Preguntas(simular=simular)),
                              lambda _: self.escanear() if not simular else None)

    def accion_grandes(self, que: str) -> None:
        rutas = list(self.grandes.selection())
        if not rutas or not self.inv:
            self.avisar("Elegí uno o más archivos de la lista.")
            return
        info = {g.ruta: g for g in self.inv.grandes}
        rutas = [r for r in rutas if r in info]
        total = sum(info[r].bytes for r in rutas)
        nombres = "\n".join(f"• {os.path.basename(r)} ({humano(info[r].bytes)})" for r in rutas[:12])
        nombres += f"\n… y {len(rutas) - 12} más" if len(rutas) > 12 else ""
        remoto = self.cfg["drive"]["remoto"]
        if que == "drive" and not remoto:
            self.avisar("Primero conectá tu cuenta en la página Google Drive.")
            self.ir("Google Drive")
            return
        if self.simular.get():
            verbo = {"papelera": "mandaría a la papelera", "borrar": "borraría para siempre",
                     "drive": f"subiría a Drive ({remoto}) y te ofrecería borrar la copia de acá"}[que]
            self.avisar(f"Modo prueba: {verbo} {len(rutas)} archivos ({humano(total)}).\n\n{nombres}\n\n"
                        "Desmarcá «Modo prueba» arriba para hacerlo de verdad.")
            return
        pregunta = {"papelera": f"¿Mando {len(rutas)} archivos ({humano(total)}) a la papelera?\n\n{nombres}\n\n"
                                "Se pueden recuperar, pero el espacio se libera recién cuando vacíes la papelera.",
                    "borrar": f"¿Borro para siempre {len(rutas)} archivos ({humano(total)})?\n\n{nombres}\n\n"
                              "No se pueden recuperar.",
                    "drive": f"¿Subo {len(rutas)} archivos ({humano(total)}) a Drive ({remoto})?\n\n{nombres}\n\n"
                             "Después de comprobar cada copia en Drive te pregunto si borro la de acá."}[que]
        if not self.dialogo_si_no(pregunta, False):
            return
        if que == "borrar" and not self.dialogo_si_no(f"Última confirmación: se borran {humano(total)} y no hay vuelta "
                                                      "atrás. ¿Seguro?", False):
            return
        delicadas = [r for r in rutas if borrar.delicada(r)]
        if delicadas and not self.dialogo_si_no(
                "Ojo: estos archivos están en carpetas que usa un programa (ocultas, ~/Android, fuera de tu carpeta "
                "personal…). Borrarlos puede romper ese programa. ¿Los incluyo?\n\n" + "\n".join(delicadas[:15]), False):
            rutas = [r for r in rutas if r not in delicadas]
            if not rutas:
                return
        carpeta_drive, raiz = self.cfg["drive"]["carpeta"], self.inv.raiz

        def trabajo():
            from zipeadito.drive import Drive
            drive = Drive(remoto, carpeta_drive) if que == "drive" else None
            liberado = movido = 0
            for r in rutas:
                try:
                    if que == "papelera":
                        print(f"  papelera: {borrar.a_papelera(r)}")
                        movido += info[r].bytes
                    elif que == "borrar":
                        borrar.borrar_definitivo(r)
                        liberado += info[r].bytes
                        print(f"  borrado {r}")
                    else:
                        rel = os.path.relpath(os.path.dirname(r), raiz)
                        destino = drive.subir(r, relativo="" if rel.startswith("..") or rel == "." else rel)
                        if destino and util.Preguntas().si_no(f"{os.path.basename(r)} quedó subido y comprobado en "
                                                              f"{destino}. ¿Borro la copia de acá?", True):
                            borrar.borrar_definitivo(r)
                            liberado += info[r].bytes
                except (OSError, RuntimeError) as e:
                    print(f"  no pude con {r}: {e}")
            if liberado:
                print(f"Liberado: {humano(liberado)}")
            if movido:
                print(f"Movido a la papelera: {humano(movido)} (sigue ocupando espacio hasta que la vacíes)")
        self.en_segundo_plano({"papelera": "mandar a la papelera", "borrar": "borrar archivos",
                               "drive": "subir a Drive"}[que], trabajo, lambda _: self.escanear(self.umbral.get()))

    def medir_caches(self) -> None:
        self.en_segundo_plano("medir cachés", caches.encontrar, self._mostrar_caches)

    def _mostrar_caches(self, items) -> None:
        if items is None:
            return
        self.cache_items = items
        self.arbol_caches.delete(*self.arbol_caches.get_children())
        for n, (c, tam, texto) in enumerate(items):
            como = " ".join(c.comando) if c.comando else "borrar su contenido"
            self.arbol_caches.insert("", "end", iid=str(n), text=c.nombre,
                                     values=(humano(tam) if tam else "ver nota",
                                             como + (" (pide contraseña)" if c.admin else ""),
                                             c.nota or texto.replace("\n", " ")[:120]))
        tema.rayar(self.arbol_caches)
        self.caches_resumen.config(text=f"{len(items)} cachés, {humano(sum(t for _, t, _ in items))} en total"
                                   if items else "No encontré cachés para limpiar.")

    def limpiar_caches(self) -> None:
        sel = [self.cache_items[int(i)] for i in self.arbol_caches.selection()]
        if not sel:
            self.avisar("Medí las cachés y elegí las que quieras limpiar.")
            return
        texto = "\n".join(f"• {c.nombre} ({humano(t) if t else 'tamaño según el programa'}): "
                          + (" ".join(c.comando) if c.comando else "borrar su contenido")
                          + (f"\n    {c.nota}" if c.nota else "") for c, t, _ in sel)
        if self.simular.get():
            self.avisar(f"Modo prueba: limpiaría esto.\n\n{texto}\n\nDesmarcá «Modo prueba» arriba para hacerlo.")
            return
        if not self.dialogo_largo("Limpiar cachés", texto, f"¿Limpio estas {len(sel)} cachés?"):
            return

        def trabajo():
            total = 0
            for c, t, _ in sel:
                print(f"{c.nombre}…")
                try:
                    hecho = caches.limpiar(c, t)
                    total += hecho
                    print(f"  listo{f', liberado {humano(hecho)}' if t else ''}")
                except OSError as e:
                    print(f"  no se pudo: {e}")
            print(f"Liberado: {humano(total)}")
            return caches.encontrar()
        self.en_segundo_plano("limpiar cachés", trabajo, self._mostrar_caches)

    def _cli_ruta(self, titulo: str, argv: list[str]) -> None:
        r = self.ruta()
        if r:
            self.cli(titulo, self.con_simular([r if a == "{r}" else a for a in argv]))

    def medios(self) -> None:
        argv = ["medios", "{r}"]
        for var, op in ((self.m_img, "--imagenes"), (self.m_vid, "--videos"), (self.m_aud, "--audio"),
                        (self.m_conv, "--convertir")):
            if var.get():
                argv.append(op)
        if len(argv) == 2 or argv[2:] == ["--convertir"]:
            self.avisar("Marcá fotos, videos o audio.")
            return
        self._cli_ruta("fotos, videos y audio", argv)

    # --- 3. Comprimir ----------------------------------------------------------------------
    def _pag_comprimir(self) -> None:
        f = self._pagina("Comprimir")
        nota = ttk.Frame(f, style="Hundido.TFrame", padding=10)
        nota.pack(fill="x")
        ttk.Label(nota, text="▲ Comprimir solo libera espacio si después borrás la carpeta original.",
                  style="Cuidado.TLabel").pack(anchor="w")
        ttk.Label(nota, text="Primero se comprime y se comprueba que el archivo esté entero; recién ahí te pregunto si "
                  "borro el original. Las dependencias no se guardan (se reinstalan) y, si no hay lockfile, anoto qué "
                  "versiones tenías.", style="Gris.TLabel", justify="left").pack(anchor="w", pady=(2, 0))
        self._envolver(nota.winfo_children()[-1], nota)
        marco, self.arbol_comp = tema.lista(f, [("p", "Proyecto", 300, "w"), ("tam", "Sin dependencias", 150, "e"),
                                                ("cambio", "Último cambio", 120, "center"), ("git", "Git", 200, "w")],
                                            alto=8)
        marco.pack(fill="both", expand=True, pady=10)
        self.arbol_comp.bind("<Double-1>", lambda e: self._abrir_seleccion(self.arbol_comp))
        op = ttk.Frame(f)
        op.pack(fill="x")
        ttk.Label(op, text="Formato").pack(side="left")
        self.formato = ttk.Combobox(op, values=["auto", "tar.zst", "7z", "zip", "tar.xz", "tar"], width=8,
                                    state="readonly")
        self.formato.set(self.cfg["formato"])
        self.formato.pack(side="left", padx=(6, 14))
        ttk.Label(op, text="Nivel").pack(side="left")
        self.nivel = ttk.Combobox(op, values=["rapido", "normal", "alto", "maximo"], width=8, state="readonly")
        self.nivel.set(self.cfg["nivel"])
        self.nivel.pack(side="left", padx=(6, 14))
        self.borrar_original = tk.BooleanVar(value=True)
        self.subir = tk.BooleanVar(value=bool(self.cfg["drive"]["remoto"]))
        self.para_windows = tk.BooleanVar(value=False)
        self.con_deps = tk.BooleanVar(value=False)
        op2 = ttk.Frame(f)
        op2.pack(fill="x", pady=(6, 0))
        for texto, var in (("Ofrecer borrar el original", self.borrar_original), ("Subir a Drive", self.subir),
                           ("Fácil de abrir en Windows (7z)", self.para_windows),
                           ("Incluir dependencias", self.con_deps)):
            ttk.Checkbutton(op2, text=texto, variable=var).pack(side="left", padx=(0, 14))
        acc = ttk.Frame(f)
        acc.pack(fill="x", pady=(8, 0))
        ttk.Button(acc, text="Elegir los sin usar", command=self._elegir_inactivos_comp).pack(side="left", padx=(0, 8))
        self._boton(acc, "Comprimir los elegidos", self.comprimir_elegidos, style="Primario.TButton")

        self._seccion(f, "Ya comprimidos")
        marco, self.arch_arbol = tema.lista(f, [("n", "Comprimido", 200, "w"), ("origen", "Era la carpeta", 260, "w"),
                                                ("tam", "Tamaño", 140, "center"), ("donde", "Está en", 100, "center"),
                                                ("fecha", "Fecha", 90, "center")], alto=4, seleccion="browse")
        marco.pack(fill="both", expand=True)
        fila = ttk.Frame(f)
        fila.pack(fill="x", pady=(8, 0))
        self._boton(fila, "Restaurar donde estaba", self.restaurar)
        ttk.Button(fila, text="Restaurar en otra carpeta…",
                   command=lambda: self.restaurar(otra=True)).pack(side="left", padx=(0, 8))
        ttk.Button(fila, text="Actualizar", command=self.cargar_archivados).pack(side="left")
        self.cargar_archivados()

    def _mostrar_comp(self) -> None:
        self.arbol_comp.delete(*self.arbol_comp.get_children())
        orden = sorted(self.inv.proyectos, key=lambda p: (p.ultimo_uso > self.limite, -p.propio.bytes))
        for p in orden:
            inactivo = p.ultimo_uso <= self.limite
            self.arbol_comp.insert("", "end", iid=p.ruta, text=self._nombre(p.ruta),
                                   values=(humano(p.propio.bytes), hace(p.ultimo_uso), self.estado_git.get(p.ruta, "")),
                                   tags=() if inactivo else ("gris",))
        tema.rayar(self.arbol_comp)

    def _elegir_inactivos_comp(self) -> None:
        if self.inv:
            self.arbol_comp.selection_set([p.ruta for p in self.inv.proyectos if p.ultimo_uso <= self.limite])

    def comprimir_elegidos(self) -> None:
        elegidos = self._elegidos(self.arbol_comp)
        if not elegidos:
            return
        from zipeadito import cli
        extra = ["--formato", self.formato.get(), "--nivel", self.nivel.get()]
        extra += ["--windows"] if self.para_windows.get() else []
        extra += ["--subir"] if self.subir.get() else []
        extra += ["--borrar-original"] if self.borrar_original.get() else []
        extra += ["--con-dependencias"] if self.con_deps.get() else []
        extra = self.con_simular(extra)
        rutas = [p.ruta for p in elegidos]
        simular = self.simular.get()

        def trabajo():
            for r in rutas:
                cli.main(["comprimir", r, *extra])
        self.en_segundo_plano("comprimir", trabajo,
                              lambda _: (self.cargar_archivados(), None if simular else self.escanear()))

    def cargar_archivados(self) -> None:
        self.arch_arbol.delete(*self.arch_arbol.get_children())
        self._arch = {}
        for n, i in enumerate(sorted(archivados.cargar(), key=lambda x: -x["fecha"])):
            donde = [x for x, ok in (("acá", i.get("local") and os.path.isfile(i["local"])),
                                     ("Drive", i.get("remoto"))) if ok]
            self.arch_arbol.insert("", "end", iid=str(n), text=i["nombre"], values=(
                _corto(i["origen"], 50) + ("  (borrada)" if i.get("original_borrado") else ""),
                f"{humano(i['bytes_original'])} → {humano(i['bytes'])}", " + ".join(donde) or "en ningún lado",
                time.strftime("%d/%m/%Y", time.localtime(i["fecha"]))))
            self._arch[str(n)] = i
        tema.rayar(self.arch_arbol)

    def restaurar(self, otra: bool = False) -> None:
        sel = self.arch_arbol.selection()
        if not sel:
            self.avisar("Elegí un comprimido de la lista.")
            return
        item = self._arch.get(sel[0])
        if item is None:
            return
        objetivo = item["local"] if item.get("local") and os.path.isfile(item["local"]) else item["origen"]
        argv = ["restaurar", objetivo]
        if otra:
            en = filedialog.askdirectory(title="¿Dónde lo descomprimo?")
            if not en:
                return
            argv += ["--en", en]
        self.cli("restaurar", argv, lambda _: self.cargar_archivados())

    # --- 4. Ordenar ------------------------------------------------------------------------
    def _pag_ordenar(self) -> None:
        f = self._pagina("Ordenar", "Agrupa las subcarpetas de la carpeta elegida en Analizar. Primero ves el plan; "
                         "no se mueve nada hasta que aceptes, nunca pisa nada y siempre se puede deshacer. Sin IA "
                         "agrupa por nombre o por tipo; con IA también por tema o contenido.")
        fila = ttk.Frame(f)
        fila.pack(fill="x", pady=(0, 6))
        self.modo_org = tk.StringVar(value="nombres")
        for valor, texto in (("nombres", "Por nombre parecido (TP1, TP2 → TP)"), ("tipo", "Por tipo de proyecto"),
                             ("ia", "Lo que sugiera la IA")):
            rb = ttk.Radiobutton(fila, text=texto, value=valor, variable=self.modo_org)
            rb.pack(side="left", padx=(0, 14))
            if valor == "ia":
                self.rb_ia = rb
        self.nota_org = ttk.Label(fila, text="", style="Chica.TLabel")
        self.nota_org.pack(side="left")
        fila = ttk.Frame(f)
        fila.pack(fill="x")
        self._boton(fila, "Ver el plan", self.ver_plan, style="Primario.TButton")
        self._boton(fila, "Mover", self.aplicar_plan)
        self._boton(fila, "Deshacer la última vez", lambda: self.cli("deshacer", ["deshacer"]))
        marco, self.plan_arbol = tema.lista(f, [("c", "Carpeta", 230, "w"), ("destino", "Va a", 250, "w"),
                                                ("motivo", "Por qué", 300, "w")], alto=14, seleccion="none")
        marco.pack(fill="both", expand=True, pady=8)
        self.plan_resumen = ttk.Label(f, text="", style="Gris.TLabel")
        self.plan_resumen.pack(anchor="w")
        self.plan = []
        self.plan_raiz = None

    def ver_plan(self) -> None:
        r = self.ruta()
        if not r:
            return
        r = os.path.realpath(r)
        modo, cfg = self.modo_org.get(), self.cfg

        def trabajo():
            if modo == "tipo":
                plan = organizar.plan_por_tipo(r, Escaner(progreso=False).escanear(r).proyectos)
            elif modo == "ia":
                icfg = dict(cfg["ia"])
                if icfg["proveedor"] in ("", "ninguno"):
                    print("Configurá la IA en la página IA.")
                    return None
                datos = ia.resumen(Escaner(progreso=False).escanear(r), icfg["enviar_contenido"])
                if not datos or not util.Preguntas().si_no(
                        f"Voy a mandar nombres, tipos, tamaños y fechas de {len(datos)} proyectos a "
                        f"{icfg['proveedor']}{' (y el comienzo de cada README)' if icfg['enviar_contenido'] else ''}."
                        " ¿Sigo?"):
                    return None
                plan = organizar.plan_desde_ia(r, ia.clasificar(datos, icfg))
            else:
                plan = organizar.plan_por_nombres(r)
            plan, problemas = organizar.validar(plan, r)
            for p in problemas:
                print(f"descarto: {p}")
            print(f"{len(plan)} carpetas para mover." if plan else "No encontré nada para reordenar con ese criterio.")
            return plan
        self.en_segundo_plano("armar plan", trabajo, lambda plan: self._mostrar_plan(r, plan))

    def _mostrar_plan(self, raiz: str, plan) -> None:
        self.plan_arbol.delete(*self.plan_arbol.get_children())
        self.plan, self.plan_raiz = plan or [], raiz
        for m in self.plan:
            avisos = organizar.avisos(m)
            self.plan_arbol.insert("", "end", text=os.path.relpath(m.origen, raiz),
                                   values=(os.path.relpath(m.destino, raiz),
                                           m.motivo + (" · ⚠ " + "; ".join(avisos) if avisos else "")),
                                   tags=("cuidado",) if avisos else ())
        tema.rayar(self.plan_arbol)
        self.plan_resumen.config(text=f"{len(self.plan)} carpetas se moverían. Tocá «Mover» para hacerlo."
                                 if self.plan else "")

    def aplicar_plan(self) -> None:
        if not self.plan:
            self.avisar("Primero mirá el plan.")
            return
        if self.simular.get():
            self.avisar("Está activado el modo prueba. Desmarcalo arriba para mover de verdad.")
            return
        plan, raiz = self.plan, self.plan_raiz
        self.en_segundo_plano("ordenar", lambda: organizar.aplicar(plan, raiz, util.Preguntas()),
                              lambda _: self._mostrar_plan(raiz, []))

    # --- Google Drive ----------------------------------------------------------------------
    def _pag_drive(self) -> None:
        f = self._pagina("Google Drive", "Zipeadito sube con rclone. Una cuenta conectada en rclone se llama «remoto». "
                         "Subir lo mismo dos veces no duplica espacio: rclone lo detecta y no lo vuelve a subir. Cada "
                         "subida se comprueba antes de ofrecerte borrar la copia de acá.")
        self.drive_estado = ttk.Label(f, text="", style="Fuerte.TLabel")
        self.drive_estado.pack(anchor="w", pady=(0, 8))
        g = ttk.Frame(f, style="Panel.TFrame", padding=12)
        g.pack(fill="x")
        ttk.Label(g, text="Cuenta (remoto)").grid(row=0, column=0, sticky="w")
        self.remoto = ttk.Combobox(g, width=24)
        self.remoto.set(self.cfg["drive"]["remoto"])
        self.remoto.grid(row=0, column=1, padx=8, pady=4, sticky="w")
        ttk.Label(g, text="Carpeta en Drive").grid(row=1, column=0, sticky="w")
        self.carpeta_drive = tk.StringVar(value=self.cfg["drive"]["carpeta"])
        ttk.Entry(g, textvariable=self.carpeta_drive, width=26).grid(row=1, column=1, padx=8, pady=4, sticky="w")
        fila = ttk.Frame(f)
        fila.pack(fill="x", pady=10)
        ttk.Button(fila, text="Guardar", style="Primario.TButton", command=self.guardar_drive).pack(side="left",
                                                                                                   padx=(0, 8))
        self._boton(fila, "Conectar una cuenta de Google…", self.conectar_drive)
        self._boton(fila, "Ver espacio libre", self.espacio_drive)
        self.refrescar_remotos()

    def refrescar_remotos(self) -> None:
        rclone = util.hay("rclone")
        if not rclone:
            self.drive_estado.config(text="■ Falta rclone, el programa que sube a Drive. Instalalo desde la página "
                                          "Programas.", style="Mal.TLabel")
            return
        try:
            r = subprocess.run([rclone, "listremotes"], capture_output=True, text=True, timeout=20)
            remotos = [x.rstrip(":") for x in r.stdout.split()]
        except (OSError, subprocess.TimeoutExpired):
            remotos = []
        self.remoto["values"] = remotos
        self.drive_estado.config(text=("● Cuentas en rclone: " + ", ".join(remotos)) if remotos
                                 else "○ Todavía no conectaste ninguna cuenta.",
                                 style="Bien.TLabel" if remotos else "Gris.TLabel")

    def guardar_drive(self) -> None:
        self.cfg["drive"]["remoto"] = self.remoto.get().strip().rstrip(":")
        self.cfg["drive"]["carpeta"] = self.carpeta_drive.get().strip() or "Zipeadito"
        self._guardar_cfg()
        self.subir.set(bool(self.cfg["drive"]["remoto"]))
        self.actualizar_estado()

    def conectar_drive(self) -> None:
        rclone = util.hay("rclone")
        if not rclone:
            self.refrescar_remotos()
            return
        nombre = self.dialogo_texto("Nombre para esta cuenta (por ejemplo gdrive):", "gdrive")
        if not nombre:
            return
        nombre = nombre.strip().rstrip(":")
        if nombre in (self.remoto["values"] or ()):
            self.avisar(f"Ya existe «{nombre}». Elegí otro nombre.", "error")
            return
        if not self.dialogo_si_no("Se va a abrir el navegador para que entres con tu cuenta de Google y le des "
                                  "permiso a rclone. Cuando termines, volvé acá. ¿Sigo?", True):
            return

        def trabajo():
            r = subprocess.run([rclone, "config", "create", nombre, "drive", "scope=drive"],
                               capture_output=True, text=True)
            print(r.stdout[-1500:] + r.stderr[-1500:])
            return r.returncode == 0

        def listo(ok):
            self.refrescar_remotos()
            if ok:
                self.remoto.set(nombre)
                self.guardar_drive()
                self.avisar(f"Listo: «{nombre}» quedó conectado y elegido.")
        self.en_segundo_plano("conectar Google Drive", trabajo, listo)

    def espacio_drive(self) -> None:
        remoto, rclone = self.remoto.get().strip().rstrip(":"), util.hay("rclone")
        if not remoto or not rclone:
            self.avisar("Elegí o conectá una cuenta primero.")
            return
        self.en_segundo_plano("espacio en Drive", lambda: print(subprocess.run(
            [rclone, "about", remoto + ":"], capture_output=True, text=True, timeout=120).stdout or "Sin respuesta."))

    # --- IA --------------------------------------------------------------------------------
    def _pag_ia(self) -> None:
        f = self._pagina("IA", "Opcional: Zipeadito funciona completo sin IA. Con un modelo conectado clasifica tus "
                         "proyectos, sugiere qué hacer con cada uno y propone cómo reorganizarlos por tema. Por defecto "
                         "solo se mandan nombres de carpetas, tipos, tamaños y fechas. Con Ollama nada sale de tu compu.")
        icfg = self.cfg["ia"]
        self.ia_falta = ttk.Frame(f, style="Hundido.TFrame", padding=10)
        ttk.Label(self.ia_falta, text="▲ Los conectores de IA no están instalados.", style="Cuidado.TLabel").pack(
            side="left")
        ttk.Button(self.ia_falta, text="Instalarlos", command=lambda: self.ir("Programas")).pack(side="left", padx=10)
        g = self._ia_g = ttk.Frame(f, style="Panel.TFrame", padding=12)
        g.pack(fill="x", pady=(8, 0))
        ttk.Label(g, text="Proveedor").grid(row=0, column=0, sticky="w")
        self.proveedor = ttk.Combobox(g, values=["ninguno", "anthropic", "ollama", "comando"], state="readonly",
                                      width=14)
        self.proveedor.set(icfg["proveedor"] or "ninguno")
        self.proveedor.grid(row=0, column=1, sticky="w", padx=8, pady=4)
        self.proveedor.bind("<<ComboboxSelected>>", lambda e: self._actualizar_ia())
        ttk.Label(g, text="Modelo").grid(row=1, column=0, sticky="w")
        self.modelo = ttk.Combobox(g, width=30)
        self.modelo.set(icfg["modelo"])
        self.modelo.grid(row=1, column=1, sticky="w", padx=8, pady=4)

        self.fila_clave = ttk.Frame(g)
        self.fila_clave.grid(row=2, column=0, columnspan=3, sticky="w", pady=4)
        ttk.Label(self.fila_clave, text="Clave de API").pack(side="left")
        self.clave = tk.StringVar()
        ttk.Entry(self.fila_clave, textvariable=self.clave, show="•", width=40).pack(side="left", padx=8)
        ttk.Button(self.fila_clave, text="Guardar clave", command=self.guardar_clave).pack(side="left")
        ttk.Button(self.fila_clave, text="Borrar clave", command=self.borrar_clave).pack(side="left", padx=8)
        self.clave_estado = ttk.Label(self.fila_clave, text="", style="Chica.TLabel")
        self.clave_estado.pack(side="left")

        self.fila_ollama = ttk.Frame(g)
        self.fila_ollama.grid(row=3, column=0, columnspan=3, sticky="w", pady=4)
        ttk.Label(self.fila_ollama, text="Dirección de Ollama").pack(side="left")
        self.url_ollama = tk.StringVar(value=icfg["url_ollama"])
        ttk.Entry(self.fila_ollama, textvariable=self.url_ollama, width=34).pack(side="left", padx=8)

        self.fila_comando = ttk.Frame(g)
        self.fila_comando.grid(row=4, column=0, columnspan=3, sticky="w", pady=4)
        ttk.Label(self.fila_comando, text="Comando").pack(side="left")
        self.comando = tk.StringVar(value=icfg["comando"])
        ttk.Entry(self.fila_comando, textvariable=self.comando, width=50).pack(side="left", padx=8)

        self.contenido = tk.BooleanVar(value=icfg["enviar_contenido"])
        ttk.Checkbutton(f, text="Mandar también el comienzo de cada README (da mejores sugerencias)",
                        variable=self.contenido).pack(anchor="w", pady=(10, 0))
        fila = ttk.Frame(f)
        fila.pack(fill="x", pady=10)
        ttk.Button(fila, text="Guardar", style="Primario.TButton", command=self.guardar_ia).pack(side="left",
                                                                                                padx=(0, 8))
        self._boton(fila, "Probar conexión", self.probar_ia)
        self._boton(fila, "Pedir sugerencias para la carpeta elegida", self.sugerencias_ia)
        self.ia_estado = self._envolver(ttk.Label(f, text=""), f)
        self.ia_estado.pack(anchor="w")
        self._actualizar_ia()

    def _actualizar_ia(self) -> None:
        hay_ia = ia.disponible()
        if hay_ia:
            self.ia_falta.pack_forget()
        else:
            self.ia_falta.pack(fill="x", pady=(0, 4), before=self._ia_g)
        self.proveedor.configure(state="readonly" if hay_ia else "disabled")
        self.modelo.configure(state="normal" if hay_ia else "disabled")
        if hasattr(self, "rb_ia"):
            self.rb_ia.state(["!disabled"] if hay_ia else ["disabled"])
            self.nota_org.config(text="" if hay_ia else "(la IA necesita sus conectores: ver Programas)")
        p = self.proveedor.get()
        self.modelo["values"] = MODELOS.get(p, [""])
        if not self.modelo.get() or (self.modelo.get() not in MODELOS.get(p, []) and p != self.cfg["ia"]["proveedor"]):
            self.modelo.set(ia.MODELOS_DEFECTO.get(p, "") if hay_ia else "")
        for fila, visible in ((self.fila_clave, p == "anthropic"), (self.fila_ollama, p == "ollama"),
                              (self.fila_comando, p == "comando")):
            if visible:
                fila.grid()
            else:
                fila.grid_remove()
        donde = ia.claves().origen("anthropic") if hay_ia else ""
        self.clave_estado.config(text=f"guardada en: {donde}" if donde else "sin clave guardada")

    def _icfg(self) -> dict:
        return {**self.cfg["ia"], "proveedor": self.proveedor.get(), "modelo": self.modelo.get().strip(),
                "url_ollama": self.url_ollama.get().strip(), "comando": self.comando.get().strip(),
                "enviar_contenido": bool(self.contenido.get())}

    def guardar_ia(self) -> None:
        self.cfg["ia"] = self._icfg()
        self._guardar_cfg()
        self.actualizar_estado()

    def guardar_clave(self) -> None:
        valor = self.clave.get().strip()
        if not valor:
            self.avisar("Pegá la clave en el campo.")
            return
        if not ia.disponible():
            self.ir("Programas")
            return
        claves = ia.claves()
        permitir = False
        if not claves.hay_llavero():
            permitir = self.dialogo_si_no(
                "No encontré el llavero del sistema (se agrega con «keyring» en Programas).\n\n"
                "¿La guardo en un archivo que solo tu usuario puede leer?", False)
            if not permitir:
                return
        try:
            donde = claves.guardar("anthropic", valor, permitir)
        except (RuntimeError, ValueError, OSError) as e:
            self.avisar(str(e), "error")
            return
        self.clave.set("")
        self._actualizar_ia()
        self.avisar(f"Clave guardada en {donde}.")

    def borrar_clave(self) -> None:
        if ia.disponible() and self.dialogo_si_no("¿Borrar la clave guardada?", False):
            ia.claves().borrar("anthropic")
            self._actualizar_ia()

    def probar_ia(self) -> None:
        icfg = self._icfg()
        self.ia_estado.config(text="Probando…", style="TLabel")
        self.en_segundo_plano("probar la IA", lambda: ia.probar(icfg),
                              lambda r: self.ia_estado.config(text=(("● " if r[0] else "■ ") + r[1]) if r else "",
                                                              style="Bien.TLabel" if r and r[0] else "Mal.TLabel"))

    def sugerencias_ia(self) -> None:
        self.guardar_ia()
        r = self.ruta()
        if r:
            self.cli("sugerencias de la IA", ["ia", r])

    # --- Aviso de disco --------------------------------------------------------------------
    def _pag_aviso(self) -> None:
        f = self._pagina("Aviso de disco", "Te avisa con una notificación cuando el disco pasa tu tope y te dice qué "
                         "podrías limpiar o comprimir. Nunca borra ni comprime nada por su cuenta.")
        vcfg = self.cfg["vigilar"]
        g = ttk.Frame(f, style="Panel.TFrame", padding=12)
        g.pack(fill="x")
        ttk.Label(g, text="Tope (%)").grid(row=0, column=0, sticky="w")
        self.tope = tk.IntVar(value=int(vcfg["tope"]))
        ttk.Spinbox(g, from_=50, to=99, textvariable=self.tope, width=5).grid(row=0, column=1, sticky="w", padx=8,
                                                                               pady=4)
        ttk.Label(g, text="Revisar cada (horas)").grid(row=1, column=0, sticky="w")
        self.cada = tk.IntVar(value=int(vcfg["cada_horas"]))
        ttk.Spinbox(g, from_=1, to=48, textvariable=self.cada, width=5).grid(row=1, column=1, sticky="w", padx=8,
                                                                              pady=4)
        ttk.Label(g, text="Discos").grid(row=2, column=0, sticky="w")
        self.rutas_aviso = tk.StringVar(value=", ".join(vcfg["rutas"]))
        ttk.Entry(g, textvariable=self.rutas_aviso, width=40).grid(row=2, column=1, sticky="w", padx=8, pady=4)
        self.ofrecer_comprimir = tk.BooleanVar(value=bool(vcfg.get("ofrecer_comprimir", True)))
        ttk.Checkbutton(g, text="Al pasar el tope, ofrecerme comprimir proyectos sin uso (siempre pregunta antes)",
                        variable=self.ofrecer_comprimir).grid(row=3, column=0, columnspan=2, sticky="w", pady=4)
        ttk.Label(g, text="Buscarlos en").grid(row=4, column=0, sticky="w")
        self.buscar_en = tk.StringVar(value=vcfg.get("buscar_en") or "~")
        ttk.Entry(g, textvariable=self.buscar_en, width=40).grid(row=4, column=1, sticky="w", padx=8, pady=4)
        fila = ttk.Frame(f)
        fila.pack(fill="x", pady=10)
        self._boton(fila, "Activar aviso automático", self.activar_aviso, style="Primario.TButton")
        self._boton(fila, "Revisar ahora", self.revisar_ahora)
        self._boton(fila, "Desactivarlo", self.desactivar_aviso)
        ttk.Button(fila, text="Probar notificación", command=self.probar_notificacion).pack(side="left")
        self.aviso_estado = ttk.Label(f, text="", style="Fuerte.TLabel")
        self.aviso_estado.pack(anchor="w")
        self._estado_aviso()

    def probar_notificacion(self) -> None:
        if not plataforma.notificar("Zipeadito", "Así se ve el aviso de disco."):
            self.avisar("No pude mostrar notificaciones en este sistema; el aviso va a quedar solo en el registro.")

    def _rutas_aviso(self) -> list[str]:
        return [x.strip() for x in self.rutas_aviso.get().split(",") if x.strip()]

    def _estado_aviso(self) -> None:
        como = {"Windows": "Programador de tareas", "macOS": "launchd", "Linux": "systemd"}[plataforma.NOMBRE_SO]
        activo = aviso.instalado()
        self.aviso_estado.config(text=f"{'● Activado' if activo else '○ Desactivado'} (usa {como}).",
                                 style="Bien.TLabel" if activo else "Gris.TLabel")
        if hasattr(self, "estado_filas"):
            self.actualizar_estado()

    def _guardar_aviso(self) -> None:
        self.cfg["vigilar"] = {"tope": int(self.tope.get()), "rutas": self._rutas_aviso(),
                               "cada_horas": int(self.cada.get()),
                               "ofrecer_comprimir": bool(self.ofrecer_comprimir.get()),
                               "buscar_en": self.buscar_en.get().strip() or "~"}
        self._guardar_cfg(avisar=False)

    def revisar_ahora(self) -> None:
        self._guardar_aviso()
        tope, rutas = self.tope.get(), self._rutas_aviso()
        ofrecer = bool(self.ofrecer_comprimir.get())
        self.en_segundo_plano("revisar el disco", lambda: aviso.revisar(rutas, tope, False, ofrecer),
                              lambda pasado: self.comprimir_por_tope() if pasado and ofrecer else None)

    def activar_aviso(self) -> None:
        self._guardar_aviso()
        tope, rutas, cada = self.tope.get(), self._rutas_aviso(), self.cada.get()
        if not self.dialogo_largo("Activar aviso", aviso.describir(tope, rutas, cada), "¿Lo activo?"):
            return
        self.en_segundo_plano("activar aviso", lambda: aviso.instalar(tope, rutas, cada, lambda _: True),
                              lambda _: self._estado_aviso())

    def desactivar_aviso(self) -> None:
        self.en_segundo_plano("desactivar aviso", aviso.desinstalar, lambda _: self._estado_aviso())

    # --- Programas (dependencias de Zipeadito) ---------------------------------------------
    def _pag_programas(self) -> None:
        f = self._pagina("Programas", "Lo que Zipeadito usa para funcionar completo en esta compu. Elegí lo que "
                         "quieras agregar: te muestro exactamente qué se va a correr y no se instala nada sin tu sí. "
                         "Lo de IA es opcional: todo lo demás funciona sin IA.")
        self.dep_gestor = ttk.Label(f, text="", style="Fuerte.TLabel")
        self.dep_gestor.pack(anchor="w")
        marco, self.dep_arbol = tema.lista(f, [("q", "Qué", 220, "w"), ("estado", "Estado", 110, "w"),
                                               ("para", "Para qué sirve", 450, "w")], alto=13)
        marco.pack(fill="both", expand=True, pady=8)
        self.dep_arbol.tag_configure("grupo", font=self.L.etiqueta)
        fila = ttk.Frame(f)
        fila.pack(fill="x")
        self._boton(fila, "Instalar lo que falta", lambda: self.instalar_dependencias(todo=True),
                    style="Primario.TButton")
        self._boton(fila, "Instalar lo elegido", lambda: self.instalar_dependencias(todo=False))
        ttk.Button(fila, text="Volver a revisar", command=self.revisar_dependencias).pack(side="left")
        self.dep_nota = self._envolver(ttk.Label(f, text="", style="Gris.TLabel", justify="left"), f)
        self.dep_nota.pack(anchor="w", pady=4)
        self._reqs = {}

    def revisar_dependencias(self) -> None:
        g = dependencias.gestor()
        so = plataforma.NOMBRE_SO
        self.dep_gestor.config(text=f"{so} · Python {sys.version.split()[0]} · gestor de paquetes: "
                               + (dependencias.NOMBRE_GESTOR.get(g, g) if g else "no encontré ninguno"))
        self.dep_nota.config(text="" if g else dependencias.COMO_CONSEGUIR_GESTOR.get(so, ""))
        self.dep_arbol.delete(*self.dep_arbol.get_children())
        self._reqs = {}
        reqs = dependencias.requisitos()
        for grupo, titulo in dependencias.GRUPOS.items():
            del_grupo = [r for r in reqs if r.grupo == grupo]
            if not del_grupo:
                continue
            nodo = self.dep_arbol.insert("", "end", text=titulo.upper(), open=True, tags=("grupo",))
            for r in del_grupo:
                ok = r.instalado
                iid = self.dep_arbol.insert(nodo, "end", text=r.nombre,
                                            values=("● instalado" if ok else "■ falta", r.para),
                                            tags=("bien" if ok else "mal",))
                self._reqs[iid] = r
        self.actualizar_estado()

    def instalar_dependencias(self, todo: bool) -> None:
        if todo:
            elegidos = [r for r in self._reqs.values() if not r.instalado and r.grupo != "ia"]
            if not elegidos and any(not r.instalado for r in self._reqs.values()):
                elegidos = [r for r in self._reqs.values() if not r.instalado]
        else:
            elegidos = [self._reqs[i] for i in self.dep_arbol.selection()
                        if i in self._reqs and not self._reqs[i].instalado]
        if not elegidos:
            self.avisar("No hay nada para instalar" + ("." if todo else " en lo que elegiste."))
            return
        pasos, no = dependencias.plan(elegidos, tiene_terminal=False)
        texto = ""
        if pasos:
            texto += "Voy a correr esto:\n\n" + dependencias.describir(pasos) + "\n"
        if no:
            texto += "\nEsto no lo puedo instalar desde acá:\n" + "\n".join(f"• {r.nombre}: {por}" for r, por in no)
        if not pasos:
            self.avisar(texto.strip())
            return
        if any(p.admin for p in pasos):
            texto += "\nTe va a pedir la contraseña de administrador en una ventanita del sistema.\n"
        if not self.dialogo_largo("Instalar", texto, "¿Lo instalo?"):
            return
        self.en_segundo_plano("instalar programas",
                              lambda: dependencias.ejecutar(pasos, salida=lambda t: print(t, end="")),
                              lambda _: (self.revisar_dependencias(), self._despues_de_instalar()))

    def _despues_de_instalar(self) -> None:
        self._actualizar_ia()
        self.escribir("Si algo recién instalado no aparece, cerrá y volvé a abrir Zipeadito.\n")

    # --- Ajustes ---------------------------------------------------------------------------
    def _pag_ajustes(self) -> None:
        f = self._pagina("Ajustes")
        g = ttk.Frame(f, style="Panel.TFrame", padding=12)
        g.pack(fill="x")
        self.aj = {}
        filas = (("sin_uso", "Proyecto sin usar si no cambió en (30d, 6m, 1a)"),
                 ("grande", "Archivo grande desde (500M, 2G)"))
        for n, (clave, texto) in enumerate(filas):
            ttk.Label(g, text=texto).grid(row=n, column=0, sticky="w")
            v = tk.StringVar(value=self.cfg[clave])
            ttk.Entry(g, textvariable=v, width=10).grid(row=n, column=1, sticky="w", padx=8, pady=4)
            self.aj[clave] = v
        self.aj_ocultas = tk.BooleanVar(value=self.cfg["incluir_ocultas"])
        ttk.Checkbutton(g, text="Revisar también carpetas ocultas fuera de proyectos",
                        variable=self.aj_ocultas).grid(row=2, column=0, columnspan=2, sticky="w", pady=(6, 0))
        ttk.Label(g, text="Idioma / Language").grid(row=3, column=0, sticky="w", pady=(8, 0))
        self._idiomas_vista = {idiomas.traducir(v) if k == "auto" else v: k for k, v in IDIOMAS.items()}
        self.aj_idioma = ttk.Combobox(g, values=list(self._idiomas_vista), state="readonly", width=28)
        elegido = self.cfg.get("idioma", "auto")
        self.aj_idioma.set(next((v for v, k in self._idiomas_vista.items() if k == elegido),
                                next(iter(self._idiomas_vista))))
        self.aj_idioma.grid(row=3, column=1, sticky="w", padx=8, pady=(8, 0))
        self._seccion(f, "Carpetas que nunca se tocan (una por línea)")
        self.aj_excluir = tk.Text(f, height=6, width=80, font=self.L.consola, bg=F["campo"], fg=F["texto"],
                                  bd=1, relief="sunken", padx=6, pady=4)
        self.aj_excluir.insert("1.0", "\n".join(self.cfg["excluir"]))
        self.aj_excluir.pack(anchor="w", fill="x")
        ttk.Label(f, text="Además nunca entro a carpetas del sistema: " + ", ".join(
            _corto(c, 40) for c in plataforma.carpetas_de_sistema()[:5]) + "…", style="Chica.TLabel",
            wraplength=760, justify="left").pack(anchor="w", pady=(6, 0))
        ttk.Button(f, text="Guardar", style="Primario.TButton", command=self.guardar_ajustes).pack(anchor="w", pady=10)
        ttk.Label(f, style="Chica.TLabel", text=f"Configuración: {config.RUTA_CONFIG}\n"
                  f"Registro de cada cambio: {config.RUTA_REGISTRO}").pack(anchor="w")

    def guardar_ajustes(self) -> None:
        try:
            util.parse_edad(self.aj["sin_uso"].get())
            util.parse_tamano(self.aj["grande"].get())
        except ValueError as e:
            self.avisar(str(e), "error")
            return
        self.cfg["sin_uso"] = self.aj["sin_uso"].get().strip()
        self.cfg["grande"] = self.aj["grande"].get().strip()
        self.cfg["incluir_ocultas"] = bool(self.aj_ocultas.get())
        self.cfg["excluir"] = [x.strip() for x in self.aj_excluir.get("1.0", "end").splitlines() if x.strip()]
        idioma_antes = idiomas.ACTUAL
        self.cfg["idioma"] = self._idiomas_vista.get(self.aj_idioma.get(), "auto")
        etiqueta = next((k for k, v in EDADES.items() if v == self.cfg["sin_uso"]), None)
        if etiqueta is None:
            etiqueta = idiomas.traducir(edad_texto(self.cfg["sin_uso"]))
            EDADES[etiqueta] = self.cfg["sin_uso"]
            self.sin_uso["values"] = list(EDADES)
        self.sin_uso.set(etiqueta)
        self._guardar_cfg()
        nuevo = idiomas.detectar(self.cfg["idioma"])
        if nuevo != idioma_antes:
            idiomas.activar(nuevo)
            self.avisar(idiomas.traducir("Listo. Los mensajes nuevos ya salen en este idioma; la ventana entera "
                                         "cambia la próxima vez que abras Zipeadito."))

    def _guardar_cfg(self, avisar: bool = True) -> None:
        try:
            ruta = config.guardar(self.cfg)
        except (OSError, TypeError, ValueError) as e:
            self.avisar(f"No pude guardar la configuración: {e}", "error")
            return
        if avisar:
            self.escribir(f"Configuración guardada en {ruta}\n")


def main() -> int:
    if tk is None:
        print("Falta Tkinter para la interfaz gráfica. En Arch: sudo pacman -S tk ; en Mac (Homebrew): "
              "brew install python-tk ; en Windows viene con el instalador de python.org.")
        return 1
    if sys.stdout is None:  # pythonw en Windows: sin consola
        sys.stdout = sys.stderr = io.StringIO()
    if plataforma.ES_WINDOWS:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)  # texto nítido en pantallas con escala
        except (AttributeError, OSError):
            pass
    raiz = tk.Tk()
    App(raiz)
    raiz.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
