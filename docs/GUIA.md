# Guía completa de Zipeadito

Todo lo que hace Zipeadito, cómo decide y cómo se configura. Para empezar rápido, mirá el [README](../README.md).

## ¿No existe ya algo así?

Hay piezas sueltas, y conviene conocerlas:

- `kondo` y `npkill`: borran `node_modules`, `target` y similares. No comprimen ni suben.
- `ncdu`, `dust`, `gdu`: muestran qué ocupa espacio. No hacen nada más.
- `rclone`: sincroniza con Drive. Zipeadito lo usa por debajo.
- `fdupes`, `rmlint`: buscan duplicados. `paccache`: limpia la caché de pacman.

Zipeadito junta todo eso en un solo flujo y agrega la compresión verificada por proyecto.

## Cómo está armado

Zipeadito son tres paquetes que se instalan por separado, en la carpeta `paquetes/`:

| Paquete | Qué es | ¿Hace falta? |
|---|---|---|
| `zipeadito` | El núcleo: escanear, limpiar, comprimir, subir, organizar, avisar. Trae el comando `zipeadito`. | Sí |
| `zipeadito-gui` | La ventana (`zipeadito-gui`). Usa el núcleo para todo, así que pregunta lo mismo que la terminal. | Opcional |
| `zipeadito-ia` | Los conectores de IA (Anthropic, Ollama o un programa tuyo) y la clave en el llavero. | Opcional |

**Sin IA funciona todo**: limpiar, comprimir, subir, restaurar, organizar por nombre parecido o por
tipo de proyecto, duplicados, cachés y el aviso de disco. Con IA además clasifica cada proyecto,
sugiere qué hacer con él y propone cómo reorganizar las carpetas por tema o contenido.

Aparte están los programas del sistema que Zipeadito usa si los tenés (7-Zip, rclone, zstd, git,
ffmpeg, Pillow, Tkinter…). La página **Programas** de la ventana, o `zipeadito deps`,
muestra cuáles faltan en tu compu y los instala con el gestor de tu sistema, siempre mostrando
el comando y preguntando antes.

## Interfaz gráfica

```bash
zipeadito-gui        # o: zipeadito gui
```

La interfaz está pensada para una sola cosa: **liberar espacio sin perder nada**, en cuatro pasos.
| | |
|---|---|
| ![Liberar](capturas/2-liberar.png) | ![Comprimir](capturas/3-comprimir.png) |
| ![Ordenar](capturas/4-ordenar.png) | ![Pregunta antes de borrar](capturas/6-pregunta-antes-de-borrar.png) |

- **Arriba, siempre**: el disco del sistema (porcentaje, cuánto queda libre y una barra con la marca
  de tu tope, 80% por defecto) y el interruptor **Modo prueba**, que viene prendido. Mientras está
  prendido se ve un cartel amarillo «NO SE CAMBIA NADA»; apagado, uno rojo «LOS CAMBIOS SON DE VERDAD».
- **Abajo**: qué se está haciendo, el progreso (por ejemplo cuántas carpetas lleva revisadas),
  **Pausar** / **Seguir**, **Cancelar** y **Ver registro**, que muestra la salida completa en una
  consola. **Pausar** frena el trabajo sin perder nada (también suspende tar, zstd, 7z o ffmpeg si
  están corriendo) y **Seguir** continúa donde quedó. **Cancelar** pregunta antes y descarta lo
  que estaba a medio hacer.

Menú de la izquierda, en orden:

1. **Analizar**: tus discos y, para la carpeta elegida, **qué podés liberar**, con un número grande
   («≈ 3,2 GB») y una fila por idea: dependencias de proyectos sin usar, comprimir proyectos sin
   usar y borrar el original, archivos grandes y cachés. Cada fila tiene su botón y al final dice
   cómo quedaría el disco. Más abajo, el estado de Drive, la IA, el aviso y los programas.
2. **Liberar**: pestañas Dependencias (con «Antes de borrar» cuando falta el archivo de versiones),
   Archivos grandes (papelera, Drive o borrar para siempre), Cachés, Repetidos y Fotos y videos.
   Además tiene tres pestañas de limpieza del sistema: **Explorar disco** (entrás a las carpetas
   con doble clic, ves cuánto ocupa cada cosa y mandás lo elegido a la papelera o lo borrás para
   siempre), **Paquetes** (solo en Arch: los que más pesan, con **Desinstalar**) e **Historial**
   (lo que Zipeadito borró o movió, lo más nuevo arriba). Respetan el Modo prueba y preguntan igual
   que en la terminal.
3. **Comprimir**: avisa que comprimir solo libera espacio si después se borra la carpeta original,
   y por eso **«Ofrecer borrar el original»** viene marcado (igual pregunta antes de borrar). Abajo,
   lo ya comprimido con **Restaurar**.
4. **Ordenar**: por nombre parecido, por tipo o con IA. Muestra el plan, en modo prueba no mueve
   nada y tiene **Deshacer**.

Herramientas: **Google Drive**, **IA** (proveedor, modelo, clave en el llavero del sistema y
**Probar conexión**), **Aviso de disco**, **Programas** (qué falta y cómo instalarlo; antes de
instalar muestra el comando exacto y pregunta) y **Ajustes**.

Cada pregunta que en la terminal sería «¿Borrar? [s/N]» acá aparece como una ventanita propia; las
que borran algo llevan un ícono de cuidado y el botón por defecto es siempre el que no cambia nada.

### Diseño

No existe una librería de temas retro para Tk (ttkbootstrap, sv-ttk o Azure son modernos), y una
interfaz web con 98.css o system.css obligaría a levantar un servidor local con todo lo que eso
implica. Por eso el tema es propio (`zipeadito_gui/tema.py`), inspirado en el Mac OS clásico
«Platinum», las mismas ideas que usa system.css: biseles dibujados píxel por píxel, barras de
título rayadas, íconos de 16×16 hechos a mano, letra monoespaciada para títulos y números y una
consola verde para el registro. Va sobre el tema «clam» de ttk, que existe en Linux, Windows y
macOS, así que se ve igual en los tres. Los colores de estado (bien, cuidado, mal) siempre van con
un símbolo y una palabra, para que se entiendan sin distinguir colores.

## Cambios

La lista de cambios de cada versión está en [CHANGELOG.md](../CHANGELOG.md).

## Instalación

### La app, sin Python

En [releases](https://github.com/Facundo-Gauna/Zipeadito/releases) está la app lista para abrir:
`Zipeadito.exe` (Windows), `Zipeadito.app` (Mac Apple Silicon o Intel) y `zipeadito` (Linux). Trae
adentro la ventana, la IA, Pillow y el llavero; los programas externos (7-Zip, rclone, ffmpeg) se
instalan desde **Programas**. Como todavía no está firmada:

- **Windows**: en «Windows protegió tu PC», **Más información → Ejecutar de todas formas**.
- **macOS**: si no la deja abrir, **Ajustes del Sistema → Privacidad y seguridad → Abrir igualmente**.

La app también sirve para la terminal:

- **Windows**: al lado de `Zipeadito.exe` (la ventana) viene `zipeadito-cli.exe`, para el Símbolo
  del sistema o PowerShell: `zipeadito-cli scan %USERPROFILE%`. Si agregás esa carpeta al PATH
  lo podés usar desde cualquier lado.
- **macOS**: `/Applications/Zipeadito.app/Contents/MacOS/Zipeadito scan ~`. Para escribir menos,
  agregá a `~/.zshrc` la línea `alias zipeadito=/Applications/Zipeadito.app/Contents/MacOS/Zipeadito`.
- **Linux**: sin nada abre la ventana, y con un comando (`./zipeadito scan ~`) funciona como
  `zipeadito`.

### Con Python

Hace falta **Python 3.12 o más nuevo**. Con **3.14** se puede comprimir en `.tar.zst` sin
instalar ningún programa extra (Python ya trae zstd), lo que viene bien en Windows y macOS.

El instalador pregunta qué partes querés (núcleo siempre; ventana e IA opcionales), usa
**pipx** para que Zipeadito quede en su propio entorno sin tocar el Python del sistema, muestra
cada comando antes de correrlo y al final revisa qué programas faltan.

Si la instalación de la ventana (o de la IA) falló, volvé a correr `python instalar.py`: reinstala
Zipeadito y la arregla. A mano, el mismo paso es:

```bash
pipx inject --force --include-apps --pip-args=--no-deps zipeadito <repo>/paquetes/zipeadito-gui
```

(`<repo>` es la carpeta donde clonaste Zipeadito; para la IA, `paquetes/zipeadito-ia` y sin
`--include-apps`.) Hace falta `--no-deps` porque el núcleo `zipeadito` ya está en el entorno de
pipx y no está en PyPI, y el instalador de pipx (uv) fallaría buscándolo ahí.

### Arch Linux

```bash
sudo pacman -S --needed python tk      # tk solo si querés la ventana
python instalar.py
```

Si no tenés pipx, el instalador ofrece instalarlo con `sudo pacman -S python-pipx`. Las
dependencias del sistema las instala con pacman (te pide la contraseña con sudo, o con una
ventanita si lo hacés desde la interfaz).

### Windows 10/11

1. Instalá Python 3.14 desde python.org (dejá marcado «tcl/tk» y «Add python.exe to PATH»).
2. Doble clic en **«Instalar en Windows.bat»**.

Las dependencias se instalan con **winget** (7-Zip, rclone, ffmpeg, git, Ollama). winget acepta
las condiciones de uso de cada programa; Zipeadito te lo avisa antes de que digas que sí. El
Explorador de Windows 11 abre los `.tar.zst` directamente; para Windows 10 usá 7-Zip o comprimí
con «Fácil de abrir en Windows (7z)».

### macOS

Instalá Python 3.14 desde python.org (trae Tkinter y zstd) o con Homebrew
(`brew install python python-tk`), y después doble clic en **«Instalar en Mac.command»**
(o `python3 instalar.py`). Las dependencias se instalan con Homebrew. Para que Zipeadito pueda
leer Documentos, Escritorio o Descargas, macOS te va a pedir permiso la primera vez.

### Agregar o quitar partes después

```bash
zipeadito deps              # qué hay y qué falta
zipeadito deps --install   # pregunta por cada cosa y muestra los comandos antes
```

O desde la página **Programas**. Para agregar la IA a mano:
`pipx inject zipeadito paquetes/zipeadito-ia` (y `anthropic` o `keyring` si los querés).

Sin instalar nada, también funciona desde esta carpeta:

```bash
PYTHONPATH=paquetes/zipeadito:paquetes/zipeadito-gui:paquetes/zipeadito-ia python -m zipeadito --help
```

### Conectar Google Drive (una sola vez)

Desde la interfaz: pestaña **Google Drive** → **Conectar una cuenta de Google**. Desde la terminal:

```bash
rclone config
#  n  (nuevo remoto) → nombre: gdrive → tipo: drive → Enter en todo lo demás
#  y  (autorizar en el navegador) → elegís tu cuenta de Google
```

Después poné `remoto = "gdrive"` en la sección `[drive]` de la configuración
o pasalo con `--remote gdrive`. Los archivos quedan en la carpeta `Zipeadito/` de tu Drive,
respetando la estructura de carpetas (por ejemplo `Zipeadito/facultad/proyectos/TP1.tar.zst`).

## Uso

Lo más simple es el asistente, que va paso a paso y pregunta en cada uno:

```bash
zipeadito wizard ~/Facundo --dry-run   # primero, solo para ver
zipeadito wizard ~/Facundo
```

O cada parte por separado:

```bash
# 1. Ver qué ocupa espacio (no toca nada)
zipeadito scan ~/Facundo
zipeadito scan ~/Facundo --estimate            # además estima cuánto achicaría comprimir

# 2. Borrar dependencias de proyectos sin cambios hace más de 6 meses
zipeadito clean ~/Facundo --dry-run
zipeadito clean ~/Facundo
zipeadito clean ~/Facundo --unused-for 1a          # solo los de hace más de un año
zipeadito clean ~/Facundo --type cache          # solo cachés (__pycache__, .pytest_cache…)

# 3. Revisar archivos de más de 1 GB
zipeadito big ~ --big 1G --remote gdrive

# 4. Fotos, videos y audio (solo lo que nombres)
zipeadito media ~/Facundo/fotos --images --dry-run
zipeadito media ~/Facundo/fotos --images --max-side 1920 --quality 80
zipeadito media ~/Videos --videos --crf 30
zipeadito media ~/Facundo --audio

# 5. Comprimir proyectos inactivos (cada uno en su propio archivo)
zipeadito compress ~/Facundo/facultad --dry-run
zipeadito compress ~/Facundo/facultad --delete-original --upload
zipeadito compress ~/Facundo/facultad/proyectos/TP1     # uno solo, aunque esté activo
zipeadito compress ~/Facundo/ideas --folders           # cada subcarpeta, sea proyecto o no
zipeadito compress ~/Facundo --dest ~/Archivados     # dejar los comprimidos en otro lado

# 6. Subir archivos sueltos a Drive
zipeadito upload TP1.tar.zst --remote gdrive --subfolder facultad

# 7. Ver lo que comprimiste y volver a tenerlo donde estaba
zipeadito archived                       # lista: carpeta original, si está local o en Drive
zipeadito restore TP1                    # lo baja de Drive si hace falta y lo deja donde estaba
zipeadito restore TP1.tar.zst            # desde un archivo local
zipeadito restore gdrive:Zipeadito/facultad/TP1.tar.zst --to ~/Facundo/facultad

# 8. Reorganizar carpetas (muestra el plan y pregunta antes de mover)
zipeadito organize ~/Facundo/facultad --dry-run            # TP1, TP2, tp-final → TP/
zipeadito organize ~/Facundo/proyectos --by type          # python/, web-js/, rust/…
zipeadito organize ~/Facundo --by ai --provider ollama   # según lo que sugiera la IA
zipeadito organize ~/Facundo --export plan.json --dry-run   # guardar el plan, editarlo…
zipeadito organize ~/Facundo --plan plan.json                 # …y aplicarlo
zipeadito undo                                          # vuelve atrás la última reorganización

# 9. Archivos repetidos de 1 MB o más
zipeadito duplicates ~/Facundo --dry-run
zipeadito duplicates ~ --min 50M

# 10. Cachés del sistema (pregunta por cada una; las de pacman y el journal piden tu contraseña)
zipeadito caches --dry-run
zipeadito caches

# 11. Aviso de disco lleno (nunca borra)
zipeadito watch                          # revisa / y ~ ahora mismo contra el tope (80%)
zipeadito watch --install               # que revise solo cada 6 h y avise con una notificación
zipeadito watch --install --limit 75 --every 12
zipeadito watch --uninstall
zipeadito watch --compress              # si pasaste el tope, ofrece comprimir proyectos sin uso

# 12. Pedirle sugerencias a una IA
zipeadito ai ~/Facundo --provider ollama --show

# 13. Explorar el disco carpeta por carpeta y borrar lo que elijas
zipeadito explore                         # arranca en tu carpeta personal
zipeadito explore ~/.cache --dry-run      # muestra lo que haría, no borra nada

# 14. Paquetes instalados, de más pesado a más liviano (solo Arch)
zipeadito packages                         # los 25 más grandes, con avisos de .pacnew/.pacsave
zipeadito packages --explicit -n 50      # solo los que instalaste vos
zipeadito packages --uninstall --dry-run

# 15. Ver qué borró o movió Zipeadito
zipeadito history                        # las últimas 50 líneas
zipeadito history -n 200 --search 2026-12   # una fecha, una ruta o cualquier texto
```

Las edades se escriben como `30d`, `2s` (semanas), `6m` (meses) o `1a` (años), y los tamaños
como `500M` o `2G`. `zipeadito COMMAND --help` muestra todas las opciones.

Los comandos y las opciones van en inglés (el idioma por defecto), pero los nombres viejos en
español siguen andando como alias; más en [Idioma](#idioma).

### Cómo decide si un proyecto está "inactivo"

Usa la fecha del último cambio en tu código y en git (`.git/HEAD`, `.git/index`), sin contar
las dependencias. También muestra cuándo se leyeron por última vez las dependencias (fecha de
acceso), que en Arch funciona porque el disco se monta con `relatime` por defecto. Si lo montaste
con `noatime`, te avisa y usa solo la fecha de cambios.

### Cómo elige el formato de compresión

| Contenido | Formato | Por qué |
| --- | --- | --- |
| Mayormente código y texto | `.tar.zst` nivel 19 | Comprime casi tanto como 7z, descomprime muchísimo más rápido y guarda permisos, enlaces y carpetas vacías de Linux |
| 80% o más ya comprimido (jpg, mp4, zip, pdf…) | `.tar.zst` nivel 3 | Volver a comprimir no ahorra casi nada; solo empaqueta rápido |
| Querés abrirlo en Windows (`--windows`) | `.7z` | 7-Zip lo abre en Windows sin problemas |
| Lo elegís vos | `--format` (tar.zst, 7z, zip, tar.xz o tar) y `--level` (rapido, normal, alto o maximo) | Para casos especiales |

Por defecto **las dependencias quedan afuera del comprimido** (se reinstalan con
`npm install`, `pip install -r requirements.txt`, etc.). Usá `--with-deps` si las
querés adentro. `.git` sí entra, así no perdés el historial.

Si el comprimido sale más grande que el original (pasa con carpetas mínimas), lo descarta.

### Qué garantiza antes de ofrecerte borrar algo

- El comprimido se escribe primero como `.nombre.partial` y solo toma su nombre final
  después de verificarlo. Si algo falla o cancelás con Ctrl+C, el parcial se borra.
- Verificación: en `.tar.*` relee el archivo y compara el contenido de cada archivo con el
  original (SHA-256). En `.7z` y `.zip` corre la prueba interna de integridad y compara
  nombres y tamaños.
- La subida a Drive se comprueba con `rclone check` (tamaño y hash).
- Nunca sigue enlaces simbólicos ni entra a otros discos montados.
- Se niega a borrar `/`, `/home`, `/usr` y tu carpeta personal entera, y tampoco nada que esté
  **adentro** de una carpeta del sistema (`/usr`, `/etc`…) ni de `~/.ssh` y `~/.gnupg`: se
  revisan las carpetas padre, no solo la ruta exacta.
- **Pide una confirmación extra** para las carpetas delicadas: las carpetas ocultas de tu carpeta
  personal (menos `~/.cache` y `~/Android`, que se limpian a menudo) y todo lo que esté fuera de
  tu carpeta personal. Hay que decir que sí una vez más, por cada ruta.
- No pisa archivos que ya existen.
- Cada cambio real queda anotado en `~/.local/state/zipeadito/registro.log` (ver
  [Historial](#historial-qué-se-borró-y-adónde-fue)).
- Dice la verdad sobre el espacio: lo que va a la papelera se informa como **«Movido a la
  papelera»** (sigue ocupando lugar hasta que la vacíes) y solo lo que se borra de verdad como
  **«Liberado»**.

### Historial: qué se borró y adónde fue

Cada borrado o movimiento real se anota en `~/.local/state/zipeadito/registro.log`, una línea por
ruta, con cinco columnas separadas por tabulaciones: **fecha**, **acción**, **ruta**, **tamaño** y
**destino** («definitivo» si se borró para siempre, o la ruta donde quedó en la papelera). Las líneas viejas, de antes de esta versión, tienen
solo tres columnas (fecha, acción y ruta) y se muestran igual.

```bash
zipeadito history                    # las últimas 50 líneas
zipeadito history -n 200             # más líneas
zipeadito history --search facultad  # solo las que contengan ese texto
```

En la ventana está la pestaña **Historial** de Liberar, con las últimas 500.

### Git: no perder trabajo que solo está en tu compu

Antes de comprimir un proyecto (y otra vez antes de ofrecer borrar el original) revisa cada
repo de git que hay adentro y te avisa si tiene archivos sin commitear, commits sin pushear,
ramas que nunca se subieron, stashes guardados o si directamente no tiene remoto. En ese caso
la pregunta "¿Comprimir igual?" viene con **no** por defecto. `zipeadito scan` también lo
muestra al lado de cada proyecto inactivo. La revisión no modifica el repo (usa
`git --no-optional-locks`, así no cambia ni la fecha de `.git/index`).

### Reorganizar carpetas sin miedo

- Primero muestra el plan completo (qué carpeta va adónde y por qué).
- Descarta cualquier movimiento que pisaría algo que ya existe, que saldría de la carpeta
  que indicaste, que movería una carpeta adentro de sí misma o que cruzaría a otro disco.
- Mueve con `rename` (instantáneo, no copia nada) y anota cada movimiento apenas lo hace en
  `~/.local/state/zipeadito/movimientos/`. `zipeadito undo` lee ese registro, devuelve
  todo a su lugar y borra las carpetas nuevas que quedaron vacías.
- Avisa si mover rompería algo: un `.venv` de Python o una caché de CMake guardan la ruta
  absoluta, así que después de moverlos conviene recrearlos.

### Duplicados

Compara primero por tamaño, después por el comienzo del archivo y recién al final por el
contenido completo (BLAKE2), así que es rápido. Ignora `node_modules`, `.venv` y similares.
Los **enlaces duros** ya existentes se cuentan una sola vez en el escaneo (dos nombres del mismo
archivo no son una copia: borrar uno no libera nada), y `~/Android` (el SDK) no se recorre.
Por cada grupo podés dejar todo, **mandar las copias a la papelera**, borrarlas del todo (elegís
cuál conservar) o reemplazarlas por **enlaces duros**: cada archivo sigue en su carpeta pero ocupan una sola vez el disco.
Ojo: con enlaces duros, si editás uno cambian todos. Antes de actuar vuelve a comprobar que
siguen siendo iguales. Siempre confirma grupo por grupo, nunca todo junto al final.

### Cachés

| Caché | Cómo se limpia |
| --- | --- |
| npm, pnpm, yarn, pip, uv, Go | su propio comando de limpieza (en los tres sistemas) |
| cargo, Gradle, Maven | borra el contenido de la caché (se vuelve a bajar al compilar) |
| Docker | `docker system prune -f` (no toca contenedores en marcha ni volúmenes) |
| **Linux** pacman | `sudo paccache -rk1` (deja la última versión; instalá `pacman-contrib`) o `sudo pacman -Sc`. El tamaño sale de una simulación de `paccache` (lo que realmente se borraría), no de toda la carpeta |
| Paquetes huérfanos (Arch) | `sudo pacman -Rns` de los huérfanos; se vuelven a comprobar justo antes de borrar |
| coredumps (Linux) | borra `/var/lib/systemd/coredump` con `sudo` |
| shaders | `~/.cache/mesa_shader_cache`, NVIDIA, radv y AMD (se regeneran solos) |
| navegadores | cachés de Firefox, Chrome, Chromium, Brave y qutebrowser (cerrá el navegador antes) |
| JetBrains, wine | cachés de los IDE de JetBrains y de wine/winetricks |
| modelos de Hugging Face | borra los modelos bajados, **sin tocar los tokens de login**; son gigas que se vuelven a bajar |
| pub-cache (Dart/Flutter) | paquetes `hosted` y `git`, sin tocar las herramientas globales |
| yay / paru | borra las compilaciones guardadas en `~/.cache` |
| journal | `sudo journalctl --vacuum-size=200M` |
| miniaturas, papelera | borra su contenido |
| Flatpak | `flatpak uninstall --unused` |
| **Windows** Temporales | borra el contenido de `%TEMP%` (lo que esté en uso se saltea) |
| Papelera de reciclaje | `Clear-RecycleBin` |
| **macOS** Homebrew | `brew cleanup -s` |
| Xcode | DerivedData y simuladores que ya no sirven (`xcrun simctl delete unavailable`) |
| CocoaPods, Papelera | borra su contenido |

En Linux, las que necesitan permisos de administrador piden tu contraseña (con `sudo` en la
terminal o con la ventana de `pkexec` desde la interfaz).

Solo aparece lo que tenés instalado y ocupa algo, y pregunta por cada una. Lo de Arch y `sudo`
solo se ve si hay `pacman`.

### Explorar el disco

`zipeadito explore [ruta]` muestra las carpetas y archivos de más grande a más chico, con su
tamaño y el porcentaje. Se maneja con: un número (entrar a esa carpeta), `..` (subir),
`b 1,3-5` (borrar esa selección), `p` (alternar papelera / borrar para siempre) y `q` (salir).
Antes de borrar lista lo elegido con sus tamaños y confirma (por defecto, no); las carpetas
delicadas piden una confirmación extra. Con `--permanent` arranca sin papelera, `-n` cambia
cuántas filas se ven y `--dry-run` no toca nada. Al final dice **«Liberado»** si fue definitivo o
**«Movido a la papelera»** si no. `~/.cache` se explora sin confirmación extra.

### Paquetes (solo Arch Linux)

`zipeadito packages` lista los paquetes instalados con su tamaño y tipo (explícito, dependencia o
AUR), el total y avisos de archivos `.pacnew` / `.pacsave` que quedaron en `/etc`. Con
`--explicit` muestra solo los que instalaste vos. Con `--uninstall` elegís cuáles sacar
(`1,3,5-7`) y **primero muestra todo lo que `pacman -Rns` se llevaría** (los paquetes que elegiste
más las dependencias que quedarían sin uso) y pregunta. Recién ahí corre `pacman -Rns`, con `sudo`
en la terminal o con la ventana de `pkexec` en la interfaz. Sin `pacman` avisa y no hace nada.

### Aviso al 80%

`zipeadito watch` mira el disco del sistema (`/` o `C:\`) y tu carpeta personal (si son el
mismo disco, lo cuenta una vez). Si pasan el tope te dice cuánto hay que liberar para bajar y
qué podrías limpiar. Con `--install` (o **Activar** en la interfaz) queda revisando solo,
cada 6 horas, sin permisos de administrador:

- **Linux**: temporizador de systemd de tu usuario (`~/.config/systemd/user/zipeadito-vigilar.*`)
  y notificación con `notify-send` (viene con `libnotify`).
- **Windows**: una tarea del Programador de tareas llamada `zipeadito-vigilar` y una
  notificación de Windows.
- **macOS**: un LaunchAgent (`~/Library/LaunchAgents/com.zipeadito.vigilar.plist`) y una
  notificación del sistema.

Te muestra lo que va a crear antes de hacerlo. **Nunca borra nada**: solo avisa.

**Comprimir al pasar el tope.** Cuando el disco pasó el tope, Zipeadito te ofrece comprimir los
proyectos que no tocás hace tiempo (6 meses por defecto), pero **nunca comprime solo**:

- En la ventana: al abrirla con el disco pasado te pregunta una vez si querés ver qué podés
  comprimir, y la tarjeta del disco tiene el botón **Ver qué comprimir**. Si decís que sí, te
  pregunta por cada proyecto antes de comprimirlo. Con el **Modo prueba** prendido te avisa y solo
  muestra lo que haría.
- En la terminal: `zipeadito watch --compress` revisa el disco; si pasaste el tope te pregunta si
  querés ver los proyectos y después pregunta por cada uno. `--to ~/Facundo` elige dónde buscar,
  `--unused-for 1a` cambia la antigüedad y `--dry-run` muestra sin comprimir.
- La revisión automática nunca comprime: la notificación solo te dice que abras Zipeadito.

Se apaga con `ofrecer_comprimir = false` en `[vigilar]` o desde la página **Aviso de disco**, donde
también elegís en qué carpeta buscar (`buscar_en`, tu carpeta personal por defecto).

### Lo que sí no se puede deshacer

- Borrar dependencias (se pueden reinstalar, pero tarda).
- Achicar fotos y videos: es con pérdida. Por eso pide confirmación por grupo y
  por defecto no toca nada dentro de proyectos (`--include-projects` para incluirlos).
- La opción "mandar a la papelera" no libera espacio hasta que vacíes la papelera; por eso
  Zipeadito dice «Movido a la papelera» y no «Liberado».
- Borrar copias repetidas y vaciar cachés (las cachés se vuelven a llenar solas cuando
  hacen falta).

## Google Drive: cómo no gastar espacio de más

- Si subís **la misma carpeta otra vez desde la web de Drive**, se crea una copia nueva y
  ocupa el doble.
- **rclone no duplica**: si el archivo ya está igual en Drive, no lo vuelve a subir. Si cambió,
  reemplaza el anterior.
- Cuando un archivo se reemplaza, Drive guarda la versión anterior un tiempo (unos 30 días)
  y esa versión también cuenta en tu espacio. Lo mismo la papelera de Drive hasta que se vacíe.
- Por eso conviene comprimir y subir **solo proyectos que ya no tocás**: el comprimido de un
  proyecto vivo cambia cada vez y deja versiones viejas ocupando lugar.

## IA opcional

Apagada por defecto. Se configura en `[ia]` o con `--provider`:

- `ollama`: corre en tu compu, nada sale de tu máquina (`ollama pull llama3.2`).
- `anthropic`: usa el SDK oficial. Tiene costo por uso.

Los conectores son el paquete `zipeadito-ia`: se agregan desde la página **Programas**, con
`zipeadito deps --install` o eligiendo la IA en el instalador. Sin ellos, Zipeadito
funciona igual y la opción «Lo que sugiera la IA» de Organizar aparece desactivada.
- `comando`: cualquier programa tuyo que reciba JSON por stdin y devuelva JSON por stdout.

### La clave de API

```bash
zipeadito ai --key          # la pide sin mostrarla y la guarda
zipeadito ai --test         # prueba la conexión sin mandar tus datos
zipeadito ai --delete-key
```

O desde la pestaña **IA** de la interfaz. La clave se guarda en el llavero del sistema
(Administrador de credenciales en Windows, Llavero en macOS, GNOME Keyring o KWallet en Linux;
hace falta el paquete `keyring`). Si no hay llavero, solo con tu permiso se guarda en un
archivo que únicamente tu usuario puede leer. La variable `ANTHROPIC_API_KEY`, si existe,
tiene prioridad. La clave nunca se escribe en la configuración ni en el registro de cambios.

### Qué se envía

Por defecto solo se mandan nombres de carpetas, tipos, tamaños, fechas y extensiones.
Con `--content` también el comienzo de cada README. Con `--show` ves exactamente lo
que se va a enviar, y siempre pregunta antes de mandar. La IA solo sugiere: no mueve ni borra nada.

## Configuración

La crea `zipeadito config` y la pestaña **Ajustes** la guarda (deja una copia `.bak` y mantiene tus
comentarios y el orden del archivo):

- Linux: `~/.config/zipeadito/config.toml`
- Windows: `%APPDATA%\zipeadito\config.toml`
- macOS: `~/Library/Application Support/zipeadito/config.toml`

`zipeadito config` muestra la ruta exacta en tu compu.

```toml
sin_uso = "6m"
grande = "500M"
formato = "auto"
nivel = "alto"
excluir = ["~/Facundo/no-tocar"]
idioma = "en"              # en (por defecto) | es

[drive]
remoto = "gdrive"
carpeta = "Zipeadito"

[medios]
lado_maximo = 2560
calidad_jpeg = 85
crf_video = 28
codec_video = "libx265"

[ia]
proveedor = "ninguno"

[vigilar]
tope = 80
rutas = ["/", "~"]
cada_horas = 6
ofrecer_comprimir = true   # al pasar el tope, ofrecer comprimir (siempre pregunta)
buscar_en = "~"
```

### Idioma

Zipeadito habla inglés o español, y **el inglés es el idioma por defecto** (el idioma del
sistema ya no se usa). Los comandos y las opciones están en inglés (`scan`, `clean`, `compress`,
`--dry-run`…) y `zipeadito --help` los muestra así. Los nombres viejos en español
(`escanear`, `limpiar`, `--simular`…) siguen andando como alias, así los scripts y el aviso de
disco que ya tenías instalado no se rompen. El español se elige en **Ajustes → Idioma / Language** (la ventana entera cambia la próxima vez que la
abras), con `idioma = "es"` en la configuración, con `zipeadito --language es …` para una sola vez
o con la variable `ZIPEADITO_IDIOMA=es`. Los nombres de los comandos son los mismos en los dos
idiomas, así un script anda igual en cualquier compu.

Lo que comprimís queda anotado en `archivados.json` (en `~/.local/state/zipeadito/`, en
`%LOCALAPPDATA%\zipeadito\` o en `~/Library/Application Support/zipeadito/estado/`); de ahí sale
`zipeadito archived` y `zipeadito restore NOMBRE`.

## Qué se probó y en qué sistema

Todo se probó en Linux (Ubuntu en una máquina de pruebas), con Python 3.12, 3.13 y 3.14, incluida
la interfaz gráfica en una pantalla virtual: escanear con progreso, calcular cuánto se puede
liberar, borrar dependencias confirmando en una ventanita, comprimir y borrar el original,
restaurar en todos los formatos (desde la lista, con los archivos idénticos al original),
organizar y deshacer, achicar fotos y videos de verdad con Pillow, ImageMagick y ffmpeg, subir y bajar con rclone, la página
Programas, pausar y seguir (con tar y otros programas suspendidos de verdad), guardar ajustes con
comentarios y comprimir en `.tar.zst` solo con Python, como pasaría en Windows o macOS. La app sin
Python de Linux se armó y se probó (ventana, escanear, comprimir y verificar en tar.zst, zip y 7z).

Los planes de instalación de pacman, winget y Homebrew se probaron simulando cada sistema (se
revisa el comando exacto que se correría), pero **no se corrieron en Arch, Windows ni Mac de
verdad**, y tampoco el instalador en esos sistemas. Lo mismo vale para el Programador de tareas,
launchd, las notificaciones, la papelera de reciclaje y la del Finder, el Llavero, el
Administrador de credenciales y la pausa en Windows. Las apps de Windows y Mac las arma GitHub
Actions: el flujo está listo en `ci/` y queda probado en esos sistemas cuando se activa (ver
[ci/LEEME.md](../ci/LEEME.md)). Si algo falla, Zipeadito muestra el error sin borrar nada.

## Pruebas

```bash
python -m unittest discover -s tests -v
```
