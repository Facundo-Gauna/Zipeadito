# Cambios

Todos los cambios de Zipeadito, del más nuevo al más viejo. El formato sigue
[Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y las versiones siguen
[versionado semántico](https://semver.org/lang/es/). La versión actual está en el archivo
[`VERSION`](VERSION); para cambiarla en todos lados: `python herramientas/version.py 0.8.0`.

## [Sin publicar]

### Cambios que rompen compatibilidad
- **Primero el inglés**: el idioma por defecto es el inglés (ya no se usa el idioma del sistema),
  y `--help` y la salida por defecto salen en inglés. Los comandos y las opciones tienen nombre
  en inglés (`scan`, `clean`, `big`, `media`, `compress`, `upload`, `restore`, `archived`,
  `organize`, `undo`, `duplicates`, `watch`, `ai`, `wizard`, `deps`, `history`, `packages`,
  `explore`; `--dry-run`, `--unused-for`, `--language`…). Los nombres en español siguen andando
  como alias ocultos, así que el aviso de disco instalado y los scripts no se rompen. El español
  se elige en Ajustes, con `--language es` o con `ZIPEADITO_IDIOMA=es`.
- `README.md` pasa a ser el inglés y el español queda en `README.es.md`.

### Agregado
- **Limpieza del sistema** (Arch Linux): paquetes huérfanos (se vuelven a comprobar antes de
  borrar), coredumps y cachés nuevas: shaders, navegadores, JetBrains, wine, modelos de Hugging Face
  (sin los tokens de login) y pub-cache (`hosted` y `git`, sin herramientas globales).
- `zipeadito paquetes`: lista los paquetes por tamaño, avisa de `.pacnew` / `.pacsave` y, con
  `--desinstalar`, muestra todo lo que `pacman -Rns` se llevaría antes de preguntar (con `pkexec`
  en la ventana).
- `zipeadito explorar`: explorador interactivo del disco con borrado, papelera o definitivo.
- `zipeadito historial`: consulta el registro de lo borrado (fecha, acción, ruta, tamaño y
  destino; las líneas viejas tienen tres columnas).
- Duplicados: opción de **mandar las copias a la papelera**.
- La ventana suma tres pestañas en Liberar: **Explorar disco**, **Paquetes** e **Historial**.

### Cambiado
- Protección de borrado más fuerte: se niega a borrar lo que esté adentro de carpetas del sistema,
  `~/.ssh` y `~/.gnupg`, y pide una confirmación extra en carpetas delicadas (ocultas de tu carpeta
  personal salvo `~/.cache` y `~/Android`, y fuera de ella).
- Duplicados confirma grupo por grupo en vez de una sola vez al final.
- Se dice «Movido a la papelera» cuando el borrado no es permanente; «Liberado» queda para lo
  que de verdad libera espacio.
- El registro guarda también el tamaño y el destino de cada ruta.

### Corregido
- La instalación de la ventana y de la IA con pipx (que ahora usa uv) fallaba con «zipeadito was
  not found in the package registry»: se agregan con `--no-deps`, se reinstala con
  `uninstall` + `install` en vez de `--force` (así se respeta `--python`) y
  `zipeadito deps --install` también los agrega. Volver a correr `python instalar.py` lo arregla.
- Los enlaces duros ya no se cuentan como duplicados: se cuentan una sola vez.
- `~/Android` (el SDK) ya no aparece entre los archivos grandes.
- El tamaño de la caché de pacman se contaba doble y se medía como toda la carpeta; ahora sale de
  una simulación de `paccache`.
- Los rangos de selección (`1-5`) ahora tienen un tope, y uno enorme ya no cuelga el prompt.
- Al subir a Drive un archivo en una carpeta delicada, ahora se pide la confirmación extra antes
  de borrarlo.

## [0.7.0] - 2026-12-19

### Agregado
- **Interfaz en inglés**: la ventana y la terminal salen en inglés si el sistema no está en
  español. Se elige en **Ajustes → Idioma / Language**, con `idioma` en la configuración, con
  `--idioma` o con `ZIPEADITO_IDIOMA`. Los nombres de los comandos siguen en español.
  `herramientas/textos.py` avisa si queda un texto sin traducir.
- **Comprimir al pasar el tope de disco**: la ventana te ofrece ver qué proyectos sin uso podés
  comprimir y `zipeadito vigilar --comprimir` hace lo mismo en la terminal. Siempre pregunta antes
  y por cada proyecto; la revisión automática nunca comprime.
- **Terminal en la app de Windows**: `zipeadito-cli.exe` viene al lado de `Zipeadito.exe`.
- `CONTRIBUTING.md`, `SECURITY.md`, código de conducta, plantillas de issues y pull requests y
  Dependabot.
- Este archivo de cambios y un solo lugar para la versión (`VERSION` y `herramientas/version.py`).

### Cambiado
- El CI revisa el código con ruff, que la versión coincida en todos lados y la cobertura de las
  pruebas (mínimo 70%). Pruebas nuevas para Google Drive, los conectores de IA, la línea de comandos
  de punta a punta y archivos comprimidos maliciosos.

### Seguridad
- Arreglos de lo que marcó SonarQube: al verificar un comprimido, la ruta del original se arma
  con lo que se listó y se comprueba que quede dentro de la carpeta; `herramientas/textos.py`
  solo acepta idiomas con catálogo; las expresiones regulares de tamaños y edades ya no retroceden.
- Versiones fijas, con hash, de lo que se usa para armar la app y correr las pruebas
  (`requisitos/`), y Dependabot las mantiene al día.

## [0.6.0] - 2026-12-18

### Agregado
- **App sin Python** para Windows, macOS (Apple Silicon e Intel) y Linux, armada con PyInstaller.
- **Pausar y seguir** un trabajo largo sin perder nada; **Cancelar** pregunta antes y descarta lo
  incompleto.
- **Papelera de Mac con «Devolver»**: Zipeadito le pide al Finder que mande las cosas a la papelera.
- Licencia MIT y README en inglés.
- Pruebas en Linux, Windows y macOS y armado de las apps con GitHub Actions, listos para activar
  (ver [ci/LEEME.md](ci/LEEME.md)).

### Cambiado
- Guardar los ajustes desde la ventana mantiene los comentarios y el orden de `config.toml`.

### Arreglado
- El instalador fallaba al elegir los conectores de IA.
- Las fotos de celular que venían giradas quedaban de costado al achicarlas.
- Los `.mov` con audio sin comprimir quedaban sin sonido en muchos reproductores.
- En Windows, sin Pillow, se podía llamar al `convert` del sistema creyendo que era ImageMagick.
- Una carpeta restaurada seguía figurando como «borrada» en la lista de comprimidos.

## [0.5.0] - 2026-12-18

Primera versión en GitHub con el nombre Zipeadito (antes se llamaba «compresor»).

### Agregado
- Interfaz retro en cuatro pasos (Analizar, Liberar, Comprimir, Ordenar), video y capturas.
- Instalador por sistema que muestra cada comando y pregunta antes.

### Cambiado
- Las reglas piden el archivo que acompaña a cada carpeta (por ejemplo `node_modules` solo si hay
  `package.json`); así `~/.gradle`, que guarda credenciales, ya no aparece como borrable.
- Si un proyecto no tiene archivo de versiones, antes de borrar se guarda la lista de paquetes.
- Se saltean las carpetas del sistema y los escaneos muestran progreso.
- En Linux la papelera es la de cada disco, como hace el explorador de archivos.
- Limpiar cachés usa la ventanita de contraseña del sistema en vez de esperar un `sudo`.
- La interfaz muestra la salida de rclone y de las cachés, y encuentra los programas en Windows.
- La estimación de cuánto libera comprimir cuenta solo si se borra el original.

### Arreglado
- **Detener** corta de verdad tar, zstd, 7z y rclone.
- Las fechas se leen bien («hace 1 año», «hace 1,5 años»).

[Sin publicar]: https://github.com/Facundo-Gauna/Zipeadito/compare/v0.7.0...HEAD
[0.7.0]: https://github.com/Facundo-Gauna/Zipeadito/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/Facundo-Gauna/Zipeadito/releases/tag/v0.6.0
[0.5.0]: https://github.com/Facundo-Gauna/Zipeadito/commit/ea0fb88
