#!/bin/bash
# Instala Zipeadito. Pide confirmación antes de cada paso.
cd "$(dirname "$0")" && python3 instalar.py
read -n 1 -s -r -p "Listo. Tocá una tecla para cerrar."
