# Seguridad

Zipeadito trabaja con tus archivos y puede guardar una clave de IA, así que los problemas de
seguridad se toman en serio.

## Versiones con arreglos

Solo la última versión publicada recibe arreglos de seguridad.

## Cómo avisar de un problema

**No abras un issue público.** Usá el aviso privado de GitHub: en la pestaña **Security** del
repositorio, **Report a vulnerability**. Contá qué pasa, cómo reproducirlo y qué versión y sistema
usás. Vas a tener una primera respuesta en unos días.

Cuentan como problemas de seguridad, por ejemplo:

- Que Zipeadito borre, pise o mueva algo sin preguntar, o fuera de la carpeta elegida.
- Que la clave de IA quede guardada o mostrada en texto plano cuando hay llavero disponible.
- Que se mande a una IA o a Drive algo que no aceptaste mandar.
- Que un archivo comprimido preparado a propósito escriba fuera de la carpeta al restaurarlo.

## Qué hace Zipeadito para protegerte

- El modo prueba viene prendido y nada se borra sin confirmar; borrar va primero a la papelera.
- Comprimir verifica el archivo antes de ofrecer borrar el original.
- Restaurar nunca pisa archivos que ya existen y bloquea rutas que salen de la carpeta.
- La clave de IA va al llavero del sistema (Llavero de macOS, Administrador de credenciales de
  Windows, Secret Service en Linux) y nunca a los registros.
