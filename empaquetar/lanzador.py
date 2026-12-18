"""Punto de entrada de la app sin Python (PyInstaller).

Sin argumentos abre la ventana. Con argumentos se comporta como el comando `zipeadito`
(así el aviso de disco puede llamar a la app con «vigilar --notificar ...»).
"""
import os
import sys


def main() -> int:
    # En Windows y Mac la app no tiene consola: print() no debe romper nada.
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    args = [a for a in sys.argv[1:] if not a.startswith("-psn_")]  # macOS viejo agrega -psn_...
    if args:
        from zipeadito.cli import main as cli
        return cli(args)
    from zipeadito_gui import main as ventana
    return ventana()


if __name__ == "__main__":
    sys.exit(main())
