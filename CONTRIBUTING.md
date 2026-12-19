# Cómo colaborar con Zipeadito

¡Gracias por querer ayudar! Zipeadito borra y mueve archivos de la gente, así que la regla de oro
es **no perder nada**: todo cambio tiene que mantener el modo prueba, las preguntas antes de borrar
o pisar, la verificación de los comprimidos y la posibilidad de deshacer.

*English speakers are welcome: issues and pull requests in English are fine.*

## Reportar un error o pedir algo

- **Error**: abrí un issue con la plantilla «Algo no funciona». Contá el sistema (Linux, Windows o
  macOS), cómo lo instalaste y qué comando o botón usaste. La salida de `zipeadito --version` y
  `zipeadito dependencias` ayuda mucho.
- **Idea**: usá la plantilla «Tengo una idea».
- **Problema de seguridad**: no abras un issue público; seguí [SECURITY.md](SECURITY.md).

## Preparar el entorno

Hace falta Python 3.12 o más nuevo. No hay que instalar nada para correr las pruebas: toman los
paquetes directo de `paquetes/`.

```bash
git clone https://github.com/Facundo-Gauna/Zipeadito.git
cd Zipeadito
python -m unittest discover -s tests -t .        # todas las pruebas
python -m zipeadito --help                        # con PYTHONPATH=paquetes/zipeadito
```

Para probar la ventana en Linux sin pantalla: `xvfb-run -a python -m unittest discover -s tests -t .`

Antes de mandar un cambio:

```bash
pip install --require-hashes -r requisitos/pruebas.txt   # versiones fijas, con su hash
ruff check .                                      # el mismo revisor que usa GitHub Actions
coverage run -m unittest discover -s tests -t . && coverage report
```

## Cómo está organizado

| Carpeta | Qué tiene |
|---|---|
| `paquetes/zipeadito` | El núcleo y la línea de comandos. No depende de nada fuera de Python. |
| `paquetes/zipeadito-gui` | La ventana (Tkinter), con el tema retro en `tema.py`. |
| `paquetes/zipeadito-ia` | Los conectores de IA (Anthropic, Ollama, un programa propio). |
| `tests/` | Las pruebas, con `unittest`. |
| `empaquetar/` | Lo que arma la app sin Python (PyInstaller). |
| `ci/` | Los flujos de GitHub Actions (ver `ci/LEEME.md`). |
| `herramientas/` | Programas para mantener el repo, como `version.py`. |
| `requisitos/` | Versiones fijas (con hash) de lo que se usa para armar la app y correr las pruebas. Se regeneran con `uv pip compile --universal --generate-hashes --python-version 3.12 requisitos/app.in -o requisitos/app.txt` (igual con `pruebas`). |

## Reglas para el código

- **Seguridad primero.** Nada se borra sin preguntar; borrar primero va a la papelera; comprimir
  verifica antes de ofrecer borrar el original; reorganizar deja un registro para deshacer.
- **Cada arreglo con su prueba.** Una prueba que falle sin el arreglo y pase con él.
- **Los tres sistemas.** Si algo depende del sistema, va en `plataforma.py`, y la prueba simula
  Windows y macOS cuando no se puede correr ahí.
- **Textos en español rioplatense, claros y sin jerga** («liberar espacio», no «purgar»). Si
  agregás un texto que ve la persona, agregá su traducción en
  `paquetes/zipeadito/zipeadito/idiomas/en.py` (la prueba de idiomas avisa si falta).
  `python herramientas/textos.py --faltan en` lista lo que falta y `--generar en` lo agrega al
  final del archivo para que lo completes. Si un texto no se traduce (un nombre propio, un
  comando), dejalo con `None`.
- Nada de dependencias nuevas obligatorias en el núcleo.

## Versiones y cambios

- Anotá tu cambio en [CHANGELOG.md](CHANGELOG.md), en «Sin publicar».
- La versión vive en `VERSION`. Para publicar una nueva: `python herramientas/version.py 0.8.0`,
  pasar «Sin publicar» a esa versión en el CHANGELOG y crear el release `v0.8.0` en GitHub.

## Licencia

Al mandar un cambio aceptás que se publique con la [licencia MIT](LICENSE) del proyecto.
