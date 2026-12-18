"""Tema retro de Zipeadito: un sistema de diseño chico, inspirado en las ventanas «Platinum» de las Mac
de fines de los 90 (las mismas ideas que system.css o 98.css en la web), hecho con ttk puro.

No hay ninguna librería de temas retro para Tkinter, así que todo sale de acá:
  - FICHAS: los colores, con un nombre por función (no por color), y la escala de letras.
  - Biseles dibujados píxel por píxel (PhotoImage) para botones, casillas y campos: se ven iguales en
    Linux, Windows y macOS porque no dependen del tema del sistema.
  - Piezas reutilizables: Ventana (marco con barra de título rayada), Medidor (disco con tope),
    Actividad (barra de bloques que se mueve mientras se trabaja), Icono (dibujos de 16x16) y Lista.
Los colores de estado (bien, cuidado, mal) siempre van con un símbolo y una palabra, nunca solos.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

# --- fichas de diseño ---------------------------------------------------------------------------
FICHAS = {
    "escritorio": "#8F9BB3",   # el fondo detrás de las ventanas
    "cara": "#DDDDDD",         # superficie de ventanas y botones
    "cara_alta": "#ECECEC",    # superficie al pasar el mouse
    "cara_baja": "#C4C4C4",    # botón apretado, pista del medidor
    "luz": "#FFFFFF",          # borde iluminado del bisel
    "sombra": "#8A8A8A",       # borde en sombra del bisel
    "linea": "#1C1C1C",        # contorno
    "campo": "#FFFFFF",        # fondo de campos y listas
    "fila_par": "#F1F1F4",     # rayado de las listas
    "texto": "#141414",
    "texto_2": "#4D4D4D",      # texto secundario (contraste 7:1 sobre la cara)
    "acento": "#2B4C9B",       # selección y botón principal
    "acento_luz": "#5B78C2",
    "acento_sombra": "#1A2F63",
    "acento_suave": "#D3DBF2",
    "bien": "#1E7B34",
    "cuidado": "#A35F00",
    "mal": "#B3261E",
    "raya": "#C2C2C2",         # rayas de la barra de título
    "consola": "#0F1512",      # el registro, como una terminal de fósforo
    "consola_texto": "#9BE39B",
    "consola_gris": "#5E7A64",
}
F = FICHAS

ESTADO = {  # símbolo + palabra: el color nunca va solo
    "bien": ("●", "bien"),
    "cuidado": ("▲", "cerca del tope"),
    "mal": ("■", "pasaste el tope"),
}


def estado_uso(pct: float, tope: float) -> str:
    return "mal" if pct >= tope else "cuidado" if pct >= tope - 10 else "bien"


class Letras:
    """Escala tipográfica. Monoespaciada para títulos y números (el toque de compu vieja), la del
    sistema para leer cómodo."""

    def __init__(self, raiz: tk.Misc):
        familias = set(tkfont.families(raiz))
        mono = next((f for f in ("Monaco", "Menlo", "Consolas", "DejaVu Sans Mono", "Liberation Mono",
                                 "Courier New") if f in familias), None)
        base = tkfont.nametofont("TkDefaultFont")
        tam = abs(base.cget("size")) or 10
        fam = base.cget("family")
        fija = mono or tkfont.nametofont("TkFixedFont").cget("family")

        def hacer(familia, delta, peso="normal"):
            return tkfont.Font(raiz, family=familia, size=tam + delta, weight=peso)
        self.cuerpo = hacer(fam, 0)
        self.chica = hacer(fam, -1)
        self.fuerte = hacer(fam, 0, "bold")
        self.subtitulo = hacer(fam, 2, "bold")
        self.titulo = hacer(fija, 4, "bold")
        self.etiqueta = hacer(fija, -1, "bold")     # rótulos en MAYÚSCULAS
        self.numero = hacer(fija, 2, "bold")
        self.heroe = hacer(fija, 20, "bold")
        self.marca = hacer(fija, 6, "bold")
        self.consola = hacer(fija, -1)
        for nombre in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
            tkfont.nametofont(nombre).configure(family=fam, size=tam)


# --- biseles píxel por píxel --------------------------------------------------------------------
def _caja(raiz, lado: int, capas: list[tuple[str, str]], relleno: str, redondear: bool = False) -> tk.PhotoImage:
    """Imagen cuadrada: cada capa es (color arriba/izquierda, color abajo/derecha), de afuera hacia adentro."""
    img = tk.PhotoImage(master=raiz, width=lado, height=lado)
    img.put(relleno, to=(0, 0, lado, lado))
    for i, (claro, oscuro) in enumerate(capas):
        a, b = i, lado - 1 - i
        img.put(claro, to=(a, a, b + 1, a + 1))       # arriba
        img.put(claro, to=(a, a, a + 1, b + 1))       # izquierda
        img.put(oscuro, to=(a, b, b + 1, b + 1))      # abajo
        img.put(oscuro, to=(b, a, b + 1, b + 1))      # derecha
    if redondear:  # esquinas apenas redondeadas, como los botones Platinum
        for x, y in ((0, 0), (lado - 1, 0), (0, lado - 1), (lado - 1, lado - 1)):
            img.transparency_set(x, y, True)
    return img


def _marca(raiz, lado: int, fondo: str, puntos: list[tuple[int, int]], color: str,
           capas: list[tuple[str, str]], redondo: bool = False) -> tk.PhotoImage:
    img = _caja(raiz, lado, capas, fondo)
    if redondo:
        for x, y in ((0, 0), (1, 0), (0, 1), (lado - 1, 0), (lado - 2, 0), (lado - 1, 1),
                     (0, lado - 1), (1, lado - 1), (0, lado - 2), (lado - 1, lado - 1), (lado - 2, lado - 1),
                     (lado - 1, lado - 2)):
            img.transparency_set(x, y, True)
    for x, y in puntos:
        img.put(color, to=(x, y, x + 1, y + 1))
    return img


TILDE = [(3, 6), (4, 7), (5, 8), (6, 7), (7, 6), (8, 5), (9, 4), (3, 7), (4, 8), (5, 9), (6, 8), (7, 7), (8, 6), (9, 5)]
PUNTO = [(x, y) for x in range(5, 8) for y in range(5, 8)] + [(4, 6), (8, 6), (6, 4), (6, 8)]


class Tema:
    """Aplica el tema a la ventana. Guarda las imágenes (Tk las borra si nadie las referencia)."""

    def __init__(self, raiz: tk.Tk):
        self.raiz = raiz
        self.letras = Letras(raiz)
        self.estilo = ttk.Style(raiz)
        self.estilo.theme_use("clam")  # base neutra que existe en los tres sistemas
        self._imgs: dict[str, tk.PhotoImage] = {}
        raiz.configure(bg=F["escritorio"])
        raiz.option_add("*TCombobox*Listbox.background", F["campo"])
        raiz.option_add("*TCombobox*Listbox.selectBackground", F["acento"])
        raiz.option_add("*TCombobox*Listbox.selectForeground", F["luz"])
        raiz.option_add("*TCombobox*Listbox.font", self.letras.cuerpo)
        self._biseles()
        self._estilos()

    def _biseles(self) -> None:
        r, i = self.raiz, self._imgs
        borde = (F["linea"], F["linea"])
        i["btn"] = _caja(r, 12, [borde, (F["luz"], F["sombra"]), (F["cara_alta"], F["cara_baja"])], F["cara"], True)
        i["btn_hover"] = _caja(r, 12, [borde, (F["luz"], F["sombra"]), (F["luz"], F["cara"])], F["cara_alta"], True)
        i["btn_abajo"] = _caja(r, 12, [borde, (F["sombra"], F["cara_alta"]), (F["cara_baja"], F["cara_baja"])],
                               F["cara_baja"], True)
        i["btn_apagado"] = _caja(r, 12, [(F["sombra"], F["sombra"]), (F["cara_alta"], F["cara_baja"])], F["cara"], True)
        i["pri"] = _caja(r, 12, [borde, (F["acento_luz"], F["acento_sombra"])], F["acento"], True)
        i["pri_hover"] = _caja(r, 12, [borde, (F["acento_suave"], F["acento_sombra"])], F["acento_luz"], True)
        i["pri_abajo"] = _caja(r, 12, [borde, (F["acento_sombra"], F["acento_luz"])], F["acento_sombra"], True)
        i["pel"] = _caja(r, 12, [borde, ("#E07A73", "#6E1611")], F["mal"], True)
        i["pel_hover"] = _caja(r, 12, [borde, ("#F0A39D", "#6E1611")], "#C9443B", True)
        i["pel_abajo"] = _caja(r, 12, [borde, ("#6E1611", "#E07A73")], "#7E1A14", True)
        hundido = [(F["sombra"], F["luz"]), (F["linea"], F["cara_alta"])]
        i["campo"] = _caja(r, 12, hundido, F["campo"])
        i["campo_apagado"] = _caja(r, 12, hundido, F["cara"])
        i["panel"] = _caja(r, 12, [(F["luz"], F["sombra"])], F["cara"])
        i["hundido"] = _caja(r, 12, [(F["sombra"], F["luz"])], F["cara"])
        caja = [(F["linea"], F["linea"]), (F["cara_baja"], F["luz"])]
        i["casilla"] = _marca(r, 13, F["campo"], [], F["linea"], caja)
        i["casilla_si"] = _marca(r, 13, F["campo"], TILDE, F["linea"], caja)
        i["casilla_no"] = _marca(r, 13, F["cara"], [], F["linea"], [(F["sombra"], F["sombra"])])
        i["radio"] = _marca(r, 13, F["campo"], [], F["linea"], caja, redondo=True)
        i["radio_si"] = _marca(r, 13, F["campo"], PUNTO, F["linea"], caja, redondo=True)
        i["radio_no"] = _marca(r, 13, F["cara"], [], F["linea"], [(F["sombra"], F["sombra"])], redondo=True)

    def _estilos(self) -> None:
        e, L, i = self.estilo, self.letras, self._imgs
        e.configure(".", background=F["cara"], foreground=F["texto"], font=L.cuerpo, bordercolor=F["linea"],
                    lightcolor=F["luz"], darkcolor=F["sombra"], troughcolor=F["cara_baja"],
                    selectbackground=F["acento"], selectforeground=F["luz"], focuscolor=F["acento"],
                    fieldbackground=F["campo"], insertcolor=F["texto"])
        e.map(".", foreground=[("disabled", F["sombra"])])
        e.configure("TFrame", background=F["cara"])
        e.configure("Escritorio.TFrame", background=F["escritorio"])
        e.configure("TLabel", background=F["cara"], foreground=F["texto"])
        for nombre, letra, color in (("Titulo", L.titulo, F["texto"]), ("Sub", L.subtitulo, F["texto"]),
                                     ("Fuerte", L.fuerte, F["texto"]), ("Gris", L.cuerpo, F["texto_2"]),
                                     ("Chica", L.chica, F["texto_2"]), ("Rotulo", L.etiqueta, F["texto_2"]),
                                     ("Numero", L.numero, F["texto"]), ("Heroe", L.heroe, F["texto"]),
                                     ("Bien", L.fuerte, F["bien"]), ("Cuidado", L.fuerte, F["cuidado"]),
                                     ("Mal", L.fuerte, F["mal"]), ("Acento", L.fuerte, F["acento"])):
            e.configure(f"{nombre}.TLabel", font=letra, foreground=color)
        e.configure("Escritorio.TLabel", background=F["escritorio"], foreground=F["luz"], font=L.etiqueta)

        # botones con bisel
        for estilo, base in (("TButton", "btn"), ("Primario.TButton", "pri"), ("Peligro.TButton", "pel")):
            elem = f"{estilo}.borde"
            apagado = "btn_apagado"
            e.element_create(elem, "image", i[base], ("disabled", i[apagado]), ("pressed", i[f"{base}_abajo"]),
                             ("active", i[f"{base}_hover"]), border=4, sticky="nsew")
            e.layout(estilo, [(elem, {"sticky": "nsew", "children": [
                ("Button.padding", {"sticky": "nsew", "children": [("Button.label", {"sticky": "nsew"})]})]})])
        e.configure("TButton", padding=(12, 5), anchor="center", foreground=F["texto"], font=L.cuerpo)
        e.map("TButton", foreground=[("disabled", F["sombra"])])
        for estilo in ("Primario.TButton", "Peligro.TButton"):
            e.configure(estilo, padding=(14, 6), foreground=F["luz"], font=L.fuerte, anchor="center")
            e.map(estilo, foreground=[("disabled", F["sombra"])])
        e.configure("Chico.TButton", padding=(8, 2))
        e.layout("Chico.TButton", e.layout("TButton"))

        # casillas y opciones
        for clase, base in (("TCheckbutton", "casilla"), ("TRadiobutton", "radio")):
            elem = f"{clase}.retro"
            e.element_create(elem, "image", i[base], ("disabled", i[f"{base}_no"]), ("selected", i[f"{base}_si"]),
                             sticky="w")
            e.layout(clase, [("Checkbutton.padding", {"sticky": "nsew", "children": [
                (elem, {"side": "left", "sticky": ""}),
                ("Checkbutton.focus", {"side": "left", "sticky": "w", "children": [
                    ("Checkbutton.label", {"sticky": "nsew"})]})]})])
            e.configure(clase, padding=(2, 3), indicatormargin=0, background=F["cara"])
            e.map(clase, background=[("active", F["cara"])])

        # campos hundidos
        e.element_create("Retro.campo", "image", i["campo"], ("disabled", i["campo_apagado"]), border=3, sticky="nsew")
        e.layout("TEntry", [("Retro.campo", {"sticky": "nsew", "children": [
            ("Entry.padding", {"sticky": "nsew", "children": [("Entry.textarea", {"sticky": "nsew"})]})]})])
        e.configure("TEntry", padding=(5, 3))
        e.configure("TCombobox", padding=(4, 2), arrowcolor=F["linea"], background=F["cara"],
                    bordercolor=F["linea"], lightcolor=F["sombra"], darkcolor=F["sombra"], arrowsize=13)
        e.map("TCombobox", fieldbackground=[("readonly", F["campo"]), ("disabled", F["cara"])],
              background=[("active", F["cara_alta"]), ("pressed", F["cara_baja"])])
        e.configure("TSpinbox", padding=(4, 2), arrowcolor=F["linea"], bordercolor=F["linea"],
                    lightcolor=F["sombra"], darkcolor=F["sombra"])

        # paneles
        e.element_create("Retro.panel", "image", i["panel"], border=2, sticky="nsew")
        e.layout("Panel.TFrame", [("Retro.panel", {"sticky": "nsew"})])
        e.configure("Panel.TFrame", padding=10)
        e.element_create("Retro.hundido", "image", i["hundido"], border=2, sticky="nsew")
        e.layout("Hundido.TFrame", [("Retro.hundido", {"sticky": "nsew"})])
        e.configure("Hundido.TFrame", padding=8)
        e.configure("TLabelframe", background=F["cara"], bordercolor=F["sombra"], lightcolor=F["luz"],
                    darkcolor=F["sombra"], relief="groove", borderwidth=2, padding=10)
        e.configure("TLabelframe.Label", background=F["cara"], foreground=F["texto"], font=L.etiqueta)
        e.configure("TSeparator", background=F["sombra"])

        # listas
        e.configure("Treeview", background=F["campo"], fieldbackground=F["campo"], foreground=F["texto"],
                    bordercolor=F["linea"], lightcolor=F["sombra"], darkcolor=F["sombra"], rowheight=24,
                    font=L.cuerpo)
        e.map("Treeview", background=[("selected", F["acento"])], foreground=[("selected", F["luz"])])
        e.configure("Treeview.Heading", background=F["cara"], foreground=F["texto"], font=L.etiqueta,
                    relief="raised", bordercolor=F["linea"], lightcolor=F["luz"], darkcolor=F["sombra"], padding=(6, 4))
        e.map("Treeview.Heading", background=[("active", F["cara_alta"])])

        # pestañas como carpetas
        e.configure("TNotebook", background=F["cara"], bordercolor=F["linea"], lightcolor=F["luz"],
                    darkcolor=F["sombra"], tabmargins=(4, 4, 4, 0))
        e.configure("TNotebook.Tab", background=F["cara_baja"], foreground=F["texto"], padding=(12, 5),
                    bordercolor=F["linea"], lightcolor=F["luz"], darkcolor=F["sombra"], font=L.cuerpo)
        e.map("TNotebook.Tab", background=[("selected", F["cara"]), ("active", F["cara_alta"])],
              font=[("selected", L.fuerte)], expand=[("selected", (1, 2, 1, 0))])

        # barras de desplazamiento
        for o in ("Vertical", "Horizontal"):
            e.configure(f"{o}.TScrollbar", background=F["cara"], troughcolor=F["cara_baja"], bordercolor=F["linea"],
                        lightcolor=F["luz"], darkcolor=F["sombra"], arrowcolor=F["linea"], gripcount=0, arrowsize=14)
            e.map(f"{o}.TScrollbar", background=[("active", F["cara_alta"])])
        e.configure("TPanedwindow", background=F["escritorio"])
        e.configure("Sash", sashthickness=6, gripcount=0, background=F["escritorio"])


# --- piezas ------------------------------------------------------------------------------------
class Ventana(tk.Frame):
    """Un marco con barra de título rayada (como las ventanas Platinum). `cuerpo` es donde va el contenido."""

    def __init__(self, padre, titulo: str, letras: Letras, alto_barra: int = 22, relleno=(14, 12)):
        super().__init__(padre, bg=F["linea"], bd=0, highlightthickness=0)
        self.letras = letras
        self.barra = tk.Canvas(self, height=alto_barra, bg=F["cara"], highlightthickness=0, bd=0)
        self.barra.pack(fill="x", padx=1, pady=(1, 0))
        tk.Frame(self, bg=F["sombra"], height=1).pack(fill="x", padx=1)
        self.cuerpo = ttk.Frame(self, padding=relleno)
        self.cuerpo.pack(fill="both", expand=True, padx=1, pady=(0, 1))
        self.titulo = titulo
        self.barra.bind("<Configure>", lambda e: self._dibujar())

    def poner_titulo(self, titulo: str) -> None:
        self.titulo = titulo
        self._dibujar()

    def _dibujar(self) -> None:
        c = self.barra
        c.delete("all")
        ancho, alto = c.winfo_width(), int(c.cget("height"))
        for y in range(4, alto - 3, 2):   # las rayas
            c.create_line(6, y, ancho - 6, y, fill=F["raya"])
            c.create_line(6, y + 1, ancho - 6, y + 1, fill=F["luz"])
        # la cajita de cerrar (decorativa, como en Platinum)
        c.create_rectangle(10, 5, 10 + alto - 10, alto - 5, fill=F["cara"], outline=F["linea"])
        c.create_line(11, 6, 9 + alto - 10, 6, fill=F["luz"])
        texto = c.create_text(ancho // 2, alto // 2, text=self.titulo, font=self.letras.etiqueta, fill=F["texto"])
        x1, y1, x2, y2 = c.bbox(texto)
        c.create_rectangle(x1 - 10, 2, x2 + 10, alto - 2, fill=F["cara"], outline="")
        c.tag_raise(texto)


class Medidor(tk.Canvas):
    """Uso del disco contra tu tope: una sola barra hundida, la parte usada en el color de estado,
    una línea punteada en el tope con su nombre y el porcentaje escrito (el color nunca va solo)."""

    def __init__(self, padre, letras: Letras, alto: int = 22, fondo: str | None = None, rotulo_tope: bool = True):
        self.alto_barra = alto
        self.rotulo_tope = rotulo_tope
        super().__init__(padre, height=alto + (18 if rotulo_tope else 2), bg=fondo or F["cara"],
                         highlightthickness=0, bd=0)
        self.letras = letras
        self.pct, self.tope = 0.0, 80.0
        self.bind("<Configure>", lambda e: self._dibujar())

    def mostrar(self, pct: float, tope: float) -> None:
        self.pct, self.tope = pct, tope
        self._dibujar()

    def _dibujar(self) -> None:
        self.delete("all")
        ancho, h = max(self.winfo_width(), 40), self.alto_barra
        a = ancho - 2
        # pista hundida
        self.create_rectangle(0, 0, a, h, fill=F["cara_baja"], outline="")
        self.create_line(0, 0, a, 0, fill=F["sombra"])
        self.create_line(0, 0, 0, h, fill=F["sombra"])
        self.create_line(0, h, a + 1, h, fill=F["luz"])
        self.create_line(a, 0, a, h, fill=F["luz"])
        # parte usada, en bloques de 2 px de separación (como los medidores viejos)
        color = F[estado_uso(self.pct, self.tope)]
        lleno = 2 + (a - 4) * min(self.pct, 100) / 100
        x, paso = 2, 9
        while x < lleno:
            self.create_rectangle(x, 2, min(x + paso - 2, lleno), h - 2, fill=color, outline="")
            x += paso
        # el tope
        xt = 2 + (a - 4) * self.tope / 100
        self.create_line(xt, -1, xt, h + 3, fill=F["linea"], width=2, dash=(4, 2))
        if self.rotulo_tope:
            self.create_text(min(max(xt, 30), ancho - 30), h + 4, anchor="n", text=f"TOPE {self.tope:g}%",
                             font=self.letras.etiqueta, fill=F["texto_2"])


class Actividad(tk.Canvas):
    """Bloques que se mueven mientras hay un trabajo en marcha (la barra «indeterminada» de antes)."""

    def __init__(self, padre, ancho: int = 120, alto: int = 14):
        super().__init__(padre, width=ancho, height=alto, bg=F["cara_baja"], highlightthickness=1,
                         highlightbackground=F["sombra"], bd=0)
        self.ancho, self.alto, self.x, self._id = ancho, alto, -40, None

    def empezar(self) -> None:
        if self._id is None:
            self._paso()

    def parar(self) -> None:
        if self._id is not None:
            self.after_cancel(self._id)
            self._id = None
        self.delete("all")

    def _paso(self) -> None:
        self.delete("all")
        for k in range(4):
            x = self.x + k * 10
            if 0 <= x < self.ancho:
                self.create_rectangle(x, 2, x + 7, self.alto - 1, fill=F["acento"], outline="")
        self.x = self.x + 4 if self.x < self.ancho else -40
        self._id = self.after(40, self._paso)


ICONOS = {
    # 16x16, un carácter por píxel: # contorno, . cara, o acento, - sombra, espacio transparente
    "disco": [
        "################",
        "#..oooooooooo..#",
        "#..oooooooooo..#",
        "#..oo######oo..#",
        "#..oo#....#oo..#",
        "#..oooooooooo..#",
        "#..............#",
        "#..............#",
        "#.############.#",
        "#.#..........#.#",
        "#.#.--------.#.#",
        "#.#..........#.#",
        "#.#.--------.#.#",
        "#.#..........#.#",
        "#.############.#",
        "################",
    ],
    "lupa": [
        "                ",
        "   #####        ",
        "  #.....#       ",
        " #..ooo..#      ",
        " #.o.....#      ",
        " #.o.....#      ",
        " #.......#      ",
        "  #.....#       ",
        "   #####-#      ",
        "         ##     ",
        "          ##    ",
        "           ##   ",
        "            ##  ",
        "             #  ",
        "                ",
        "                ",
    ],
    "escoba": [
        "            ##  ",
        "           ##   ",
        "          ##    ",
        "         ##     ",
        "        ##      ",
        "       ##       ",
        "      ##        ",
        "    ######      ",
        "   #oooooo#     ",
        "  #oooooooo#    ",
        "  #o#o#o#o#     ",
        " #o#o#o#o#      ",
        " #########      ",
        "                ",
        "                ",
        "                ",
    ],
    "caja": [
        "                ",
        "  ############  ",
        " #oooooooooooo# ",
        "################",
        "#..............#",
        "#.....####.....#",
        "#.....#..#.....#",
        "#.....####.....#",
        "#..............#",
        "#..............#",
        "#..............#",
        "#..............#",
        "#--------------#",
        "################",
        "                ",
        "                ",
    ],
    "carpetas": [
        "                ",
        " #####          ",
        "#ooooo#######   ",
        "#oooooooooooo#  ",
        "#o##########o#  ",
        "#o#.........#o# ",
        "#o#.........#o# ",
        "#o#.#####...#o# ",
        "#o#.........#o# ",
        "#o#.#######.#o# ",
        "#o#.........#o# ",
        "#o###########o# ",
        "#ooooooooooooo# ",
        " ############## ",
        "                ",
        "                ",
    ],
}


def icono(raiz, nombre: str, escala: int = 2, acento: str | None = None) -> tk.PhotoImage:
    filas = ICONOS[nombre]
    colores = {"#": F["linea"], ".": F["campo"], "o": acento or F["acento"], "-": F["sombra"]}
    img = tk.PhotoImage(master=raiz, width=16 * escala, height=16 * escala)
    for y, fila in enumerate(filas):
        for x, ch in enumerate(fila):
            if ch == " ":
                for dx in range(escala):
                    for dy in range(escala):
                        img.transparency_set(x * escala + dx, y * escala + dy, True)
            else:
                img.put(colores[ch], to=(x * escala, y * escala, (x + 1) * escala, (y + 1) * escala))
    return img


def lista(padre, columnas: list[tuple[str, str, int, str]], alto: int = 10, seleccion: str = "extended"):
    """Treeview con barra de desplazamiento y filas rayadas. columnas: (id, título, ancho, alineación).
    La primera es la columna de árbol (#0). Devuelve (marco, treeview)."""
    marco = ttk.Frame(padre)
    ids = [c[0] for c in columnas[1:]]
    t = ttk.Treeview(marco, columns=ids, height=alto, selectmode=seleccion)
    for cid, titulo, ancho, alin in columnas:
        col = "#0" if cid == columnas[0][0] else cid
        t.heading(col, text=titulo, anchor="w" if alin == "w" else alin)
        t.column(col, width=ancho, anchor=alin, stretch=alin == "w")
    barra = ttk.Scrollbar(marco, orient="vertical", command=t.yview)
    t.configure(yscrollcommand=barra.set)
    barra.pack(side="right", fill="y")
    t.pack(side="left", fill="both", expand=True)
    t.tag_configure("par", background=F["fila_par"])
    t.tag_configure("cuidado", foreground=F["cuidado"])
    t.tag_configure("mal", foreground=F["mal"])
    t.tag_configure("bien", foreground=F["bien"])
    t.tag_configure("gris", foreground=F["texto_2"])
    return marco, t


def rayar(t: ttk.Treeview) -> None:
    """Vuelve a poner el rayado después de cargar filas."""
    for n, iid in enumerate(t.get_children()):
        tags = [x for x in t.item(iid, "tags") if x != "par"]
        if n % 2:
            tags.append("par")
        t.item(iid, tags=tags)
