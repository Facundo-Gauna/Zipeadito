"""zipeadito-gui: la ventana de Zipeadito (Tkinter). Usa el núcleo «Zipeadito» para todo el trabajo."""

__version__ = "0.6.0"


def main() -> int:
    from zipeadito_gui.app import main as _main
    return _main()
