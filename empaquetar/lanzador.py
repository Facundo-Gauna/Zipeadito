"""Punto de entrada de la app sin Python (PyInstaller).

- `Zipeadito` (la app): sin argumentos abre la ventana; con argumentos se comporta como el
  comando `zipeadito` (así el aviso de disco puede llamar a la app con «vigilar --notificar ...»).
- `zipeadito-cli` (solo en Windows, donde la app no tiene consola): siempre es la terminal.
  Sin argumentos muestra la ayuda.
"""
import os
import sys

AYUDA_DOBLE_CLIC = ("\nEsto es Zipeadito para la terminal. Abrí «Símbolo del sistema» o PowerShell en esta "
                    "carpeta y escribí, por ejemplo:\n    zipeadito-cli escanear %USERPROFILE%\n"
                    "Para la ventana, abrí Zipeadito.exe.\n")


def es_terminal_de_windows(programa: str) -> bool:
    return os.path.splitext(os.path.basename(programa))[0].lower().endswith("-cli")


def abierto_con_doble_clic() -> bool:
    """En Windows, si la consola es solo nuestra, nos abrieron con doble clic y se cerraría al terminar."""
    if os.name != "nt":
        return False
    try:
        import ctypes
        lista = (ctypes.c_uint32 * 4)()
        return ctypes.windll.kernel32.GetConsoleProcessList(lista, 4) <= 1
    except Exception:
        return False


def main() -> int:
    # En Windows y Mac la app no tiene consola: print() no debe romper nada.
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    args = [a for a in sys.argv[1:] if not a.startswith("-psn_")]  # macOS viejo agrega -psn_...
    terminal = es_terminal_de_windows(sys.argv[0])
    if args or terminal:
        from zipeadito.cli import main as cli
        if args:
            return cli(args)
        try:
            cli(["--help"])
        except SystemExit:
            pass
        if abierto_con_doble_clic():
            print(AYUDA_DOBLE_CLIC)
            input("Tocá Enter para cerrar.")
        return 0
    from zipeadito_gui import main as ventana
    return ventana()


if __name__ == "__main__":
    sys.exit(main())
