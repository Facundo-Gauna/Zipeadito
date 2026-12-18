"""Traduce los textos de la ventana cuando el idioma no es español.

Los textos de Zipeadito están escritos en español en el código. En vez de cambiar cada etiqueta,
se traducen justo antes de llegar a Tk: el texto de botones, etiquetas, pestañas, títulos y
dibujos del lienzo pasa por `zipeadito.idiomas.traducir`. Las rutas y nombres de archivos de las
tablas solo se traducen si son una frase entera del catálogo, así nunca se toca el nombre de una
carpeta del usuario.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from zipeadito import idiomas

_CLAVES = {"text", "label", "title"}
_instalado = False


def _traducir_opciones(opciones):
    if not isinstance(opciones, dict) or idiomas.ACTUAL == "es":
        return opciones
    out = dict(opciones)
    for clave, valor in opciones.items():
        nombre = clave[1:] if isinstance(clave, str) and clave.startswith("-") else clave
        if nombre in _CLAVES and isinstance(valor, str):
            out[clave] = idiomas.traducir(valor)
    return out


def _traducir_valores(opciones):
    """Para las filas de las tablas: el texto completo, y cada valor solo si es una frase entera."""
    out = _traducir_opciones(opciones)
    if out is opciones or not isinstance(out, dict):
        return out
    for clave in ("values", "-values"):
        valores = out.get(clave)
        if isinstance(valores, (list, tuple)):
            out[clave] = type(valores)(idiomas.traducir(v, pedazos=False) if isinstance(v, str) else v
                                       for v in valores)
    return out


def instalar() -> None:
    """Engancha Tk una sola vez. Si después el idioma vuelve a español, los ganchos no hacen nada."""
    global _instalado
    if _instalado:
        return
    _instalado = True

    opciones_originales = tk.Misc._options

    def _options(self, cnf, kw=None):
        return opciones_originales(self, _traducir_opciones(cnf), _traducir_opciones(kw))
    tk.Misc._options = _options

    formato_original = ttk._format_optdict

    def _format_optdict(optdict, script=False, ignore=None):
        return formato_original(_traducir_valores(optdict), script, ignore)
    ttk._format_optdict = _format_optdict

    titulo_original = tk.Wm.wm_title

    def wm_title(self, string=None):
        return titulo_original(self, idiomas.traducir(string) if isinstance(string, str) else string)
    tk.Wm.wm_title = tk.Wm.title = wm_title
