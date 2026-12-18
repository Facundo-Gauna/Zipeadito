"""Permite correr las pruebas sin instalar nada: agrega las tres carpetas de paquetes al path."""
import os
import sys

_raiz = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "paquetes")
for _p in ("zipeadito", "zipeadito-gui", "zipeadito-ia"):
    _r = os.path.normpath(os.path.join(_raiz, _p))
    if _r not in sys.path:
        sys.path.insert(0, _r)

# las pruebas comparan mensajes en español: no dependen del idioma de la máquina que las corre
os.environ["ZIPEADITO_IDIOMA"] = "es"
