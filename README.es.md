<div align="center">

[English](README.md) · **Español**

# Zipeadito

**Recuperá gigas de tu disco sin perder ni un proyecto.**

Encuentra los `node_modules`, `.venv` y `target` olvidados, comprime lo que no usás
y lo sube a Google Drive. Todo con una ventana retro que te pregunta antes de tocar nada.

![Sin Python o Python 3.12+](https://img.shields.io/badge/Python-opcional-3776AB?logo=python&logoColor=white)
![Linux](https://img.shields.io/badge/Linux-listo-1E7B34)
![Windows](https://img.shields.io/badge/Windows-10%20%2F%2011-2B4C9B)
![macOS](https://img.shields.io/badge/macOS-soportado-555555)
![Versión](https://img.shields.io/badge/versi%C3%B3n-0.7.0-A35F00)
![Licencia MIT](https://img.shields.io/badge/licencia-MIT-1E7B34)

![Zipeadito en acción](docs/demo.gif)

</div>

## El problema

Tenés el disco al 80% y no sabés por qué. Abrís la carpeta de la facultad y cada TP viejo
tiene 300 MB de `node_modules` que no tocás hace un año. Comprimir el disco entero no
sirve, y borrar a mano da miedo: ¿y si después lo necesito?

**Zipeadito hace la limpieza por vos, proyecto por proyecto, y nunca borra nada sin
preguntarte.**

## Qué hace

| | |
|---|---|
| 🔍 **Analiza** | Te dice en un número cuánto podés liberar y de dónde sale, sin tocar nada. |
| 🧹 **Libera** | Borra dependencias y builds que se vuelven a crear con un comando (`npm install`, `pip install`…). Más de 40 tipos: Node, Python, Rust, Java, .NET, Flutter, PHP y más. |
| 📦 **Comprime** | Cada proyecto en su propio archivo, con el mejor formato para su contenido. Comprueba que esté entero antes de ofrecerte borrar el original. |
| ☁️ **Sube a Drive** | Con rclone, sin duplicar lo que ya está subido. Y lo restaura donde estaba con un clic. |
| 🗂️ **Ordena** | Junta carpetas parecidas (`TP1`, `TP2`, `tp-final` → `TP/`) o por tipo de proyecto. Te muestra el plan y se puede deshacer. |
| 🧰 **Limpia el sistema** | En Arch: paquetes huérfanos y los que más pesan, cachés (pacman, shaders, navegadores, JetBrains, wine, modelos de Hugging Face) y coredumps. Siempre muestra qué se va a sacar antes. |
| 🧭 **Explora el disco** | Entrás carpeta por carpeta, ves qué pesa más y borrás lo que elijas, en la terminal o en la ventana. |
| 🖼️ **Achica medios** | Fotos, videos y audio, solo si lo pedís. |
| 🔔 **Te avisa** | Una notificación cuando el disco pasa tu tope (80% por defecto), y te ofrece comprimir lo que no usás, preguntando antes. |
| 🤖 **IA opcional** | Ollama local, la API de Anthropic o tu propio programa, para clasificar y reorganizar por tema. Sin IA funciona todo igual. |

## Hecho para no perder nada

- **Modo prueba prendido por defecto**: ves lo que pasaría antes de que pase.
- **Pregunta antes de borrar**, siempre, y el botón por defecto es el que no cambia nada.
- **Verifica cada comprimido** antes de ofrecerte borrar la carpeta original.
- **Avisa si tenés trabajo de git sin subir** (cambios sin commitear, commits sin pushear).
- **Anota las versiones** de tus paquetes cuando un proyecto no tiene archivo de versiones.
- **No toca carpetas del sistema** ni configuraciones con credenciales (como `~/.gradle`), ni
  nada que esté adentro de ellas (`~/.ssh`, `~/.gnupg`), y pide una confirmación extra en las
  carpetas delicadas.
- **Deja un historial** de lo que borró o movió (fecha, ruta, tamaño y destino):
  `zipeadito history`.
- **Dice la verdad sobre el espacio**: lo que va a la papelera es «Movido a la papelera», no «Liberado».
- **Papelera primero**: lo que mandás a la papelera se recupera desde tu explorador de archivos
  (en Mac, con «Devolver»).
- **Pausar no es cancelar**: frená un trabajo largo cuando quieras y seguí donde quedó.

## Instalación

### La app, sin instalar Python

Bajá el archivo de tu sistema desde la página de
[releases](https://github.com/Facundo-Gauna/Zipeadito/releases), descomprimilo y abrilo:

| Sistema | Archivo |
|---|---|
| Windows 10 / 11 | `Zipeadito-windows.zip` → `Zipeadito.exe` (y `zipeadito-cli.exe` para la terminal) |
| Mac con Apple Silicon (M1, M2…) | `Zipeadito-mac-apple-silicon.zip` → `Zipeadito.app` |
| Mac con Intel | `Zipeadito-mac-intel.zip` → `Zipeadito.app` |
| Linux | `Zipeadito-linux.tar.gz` → `zipeadito` |

La app todavía no está firmada, así que la primera vez el sistema avisa:

- **Windows**: en «Windows protegió tu PC», tocá **Más información → Ejecutar de todas formas**.
- **macOS**: si dice que no puede verificar al desarrollador, andá a **Ajustes del Sistema →
  Privacidad y seguridad** y tocá **Abrir igualmente**.

La app trae todo lo de Python adentro (la ventana, la IA, Pillow y el llavero). Los programas
externos como 7-Zip, rclone o ffmpeg se instalan desde **Programas**, igual que en la versión
con Python.

La app también funciona en la terminal: en Windows con `zipeadito-cli.exe` y en Mac y Linux con
el mismo programa y un comando (detalles en la [guía](docs/GUIA.md)).

### Con Python

Necesitás **Python 3.12 o más nuevo** (con 3.14 se puede comprimir en `.tar.zst` sin instalar nada extra).

```bash
git clone https://github.com/Facundo-Gauna/Zipeadito.git
cd Zipeadito
python instalar.py
```

- **Windows**: doble clic en **«Instalar en Windows.bat»**.
- **macOS**: doble clic en **«Instalar en Mac.command»**.
- **Arch Linux**: antes, `sudo pacman -S --needed python tk`.

Si la instalación de la ventana falló, volvé a correr `python instalar.py` y la arregla. A mano:

```bash
pipx inject --force --include-apps --pip-args=--no-deps zipeadito <repo>/paquetes/zipeadito-gui
```

El instalador te pregunta qué partes querés, muestra cada comando antes de correrlo y al final
te ofrece instalar lo que falte (7-Zip, rclone, zstd…) con el gestor de tu sistema: pacman,
apt, winget o Homebrew.

## Usalo

```bash
zipeadito-gui                          # abre la ventana
```

O desde la terminal:

```bash
zipeadito wizard ~/Proyectos --dry-run   # el asistente completo, solo para ver
zipeadito clean ~/Proyectos          # borrar dependencias de lo que no usás
zipeadito compress ~/Proyectos --delete-original --upload
zipeadito restore TP1                # volver a tenerlo donde estaba
```

La ventana y la terminal hacen lo mismo y preguntan lo mismo. El idioma por defecto es el
**inglés** (también los comandos y las opciones); el español se elige en **Ajustes** o con
`zipeadito --language es`. Los nombres viejos en español (`escanear`, `limpiar`, `--simular`…)
siguen andando como alias. `zipeadito --help` lista todos los comandos.

## Capturas

| | |
|---|---|
| ![Analizar: cuánto podés liberar](docs/capturas/1-analizar.png) | ![Liberar: dependencias de proyectos sin usar](docs/capturas/2-liberar.png) |
| ![Comprimir: cada proyecto en su archivo](docs/capturas/3-comprimir.png) | ![Siempre pregunta antes de borrar](docs/capturas/6-pregunta-antes-de-borrar.png) |

El diseño es un tema propio inspirado en el Mac OS clásico «Platinum», hecho sobre Tkinter
para que se vea igual en Linux, Windows y macOS.

## Más información

La [guía completa](docs/GUIA.md) explica cada comando, cómo decide si un proyecto está
inactivo, cómo elige el formato, qué garantiza antes de borrar, Drive, la IA y la configuración.

> Antes se llamaba «compresor». Si ya lo usabas, la primera vez que abras Zipeadito copia tus
> ajustes y la lista de lo que comprimiste, y sigue leyendo la clave de IA que habías guardado.

## Estado

Versión 0.7.0. Las pruebas automáticas pasan en Linux con Python 3.12, 3.13 y 3.14, incluida la
interfaz gráfica, y la app sin Python para Linux se armó y se probó. El repo trae listas las
pruebas automáticas para Windows y macOS y el armado de sus apps con GitHub Actions
([cómo activarlo](ci/LEEME.md)); hasta que corran ahí, las partes propias de esos sistemas
(papelera, notificaciones, llavero, pausar) se probaron simulando el sistema, no en una compu
real. Si algo falla, Zipeadito muestra el error sin borrar nada, y los reportes son bienvenidos
en [Issues](https://github.com/Facundo-Gauna/Zipeadito/issues).

```bash
python -m unittest discover -s tests -v   # correr las pruebas
```

## Licencia

[MIT](LICENSE). Podés usarlo, cambiarlo y compartirlo libremente.
